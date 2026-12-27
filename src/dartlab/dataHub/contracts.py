"""Unified Data Workbench의 immutable public contract와 typed projection."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, Mapping

from dartlab.dataHub.materialization.contracts import MaterializationDirective

if TYPE_CHECKING:
    import polars as pl
    import pyarrow as pa


def _requireStringTuple(value: Any, name: str) -> None:
    """Public sequence field가 string을 문자 단위 sequence로 오인하지 않게 한다."""

    if not isinstance(value, tuple):
        raise TypeError(f"{name}은 string tuple이어야 합니다")
    if any(type(item) is not str or not item.strip() for item in value):
        raise ValueError(f"{name}에는 비어 있지 않은 string만 사용할 수 있습니다")


def _requireJsonTree(value: Any, name: str) -> None:
    """Query identity에 들어가는 값은 주소 repr이 필요 없는 JSON tree로 제한한다."""
    if value is None or type(value) in {str, int, bool}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError(f"{name}에는 finite float만 사용할 수 있습니다")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if type(key) is not str:
                raise TypeError(f"{name}의 key는 string이어야 합니다")
            _requireJsonTree(item, f"{name}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _requireJsonTree(item, f"{name}[{index}]")
        return
    raise TypeError(f"{name}에는 JSON-safe 값만 사용할 수 있습니다")


@dataclass(frozen=True, slots=True)
class TimeContext:
    """Data query의 valid time과 knowledge cutoff."""

    validAt: str | None = None
    knownAt: str | None = None

    def __post_init__(self) -> None:
        for name in ("validAt", "knownAt"):
            value = getattr(self, name)
            if value is not None and (type(value) is not str or not value.strip()):
                raise ValueError(f"{name}은 비어 있지 않은 string이어야 합니다")


@dataclass(frozen=True, slots=True)
class QueryBudget:
    """한 query가 사용할 수 있는 결과와 실행 예산."""

    maxRows: int = 100_000
    maxBytes: int = 64 * 1024 * 1024
    timeoutMs: int = 30_000
    maxAssets: int = 32
    maxSubjects: int = 1_000
    maxConcurrency: int = 4

    def __post_init__(self) -> None:
        for name in ("maxRows", "maxBytes", "timeoutMs", "maxAssets", "maxSubjects", "maxConcurrency"):
            value = getattr(self, name)
            if type(value) is not int:
                raise TypeError(f"{name}은 int여야 합니다")
            if value <= 0:
                raise ValueError(f"{name}은 양수여야 합니다")


@dataclass(frozen=True, slots=True)
class NativeProjection:
    """Owner native schema를 partition별로 보존한다."""

    kind: Literal["native"] = "native"

    def __post_init__(self) -> None:
        if self.kind != "native":
            raise ValueError("NativeProjection.kind가 유효하지 않습니다")


@dataclass(frozen=True, slots=True)
class RecordsProjection:
    """Scalar와 text leaf를 tagged knowledge record로 투영한다."""

    kind: Literal["records"] = "records"

    def __post_init__(self) -> None:
        if self.kind != "records":
            raise ValueError("RecordsProjection.kind가 유효하지 않습니다")


@dataclass(frozen=True, slots=True)
class FactorProjection:
    """Scalar-compatible observation을 factor long schema로 투영한다."""

    measures: tuple[str, ...] = ()
    unit: str | None = None
    frequency: str | None = None
    kind: Literal["factor"] = "factor"

    def __post_init__(self) -> None:
        _requireStringTuple(self.measures, "FactorProjection.measures")
        if self.unit is not None and (type(self.unit) is not str or not self.unit.strip()):
            raise ValueError("FactorProjection.unit은 비어 있지 않은 string이어야 합니다")
        if self.frequency is not None and (type(self.frequency) is not str or not self.frequency.strip()):
            raise ValueError("FactorProjection.frequency는 비어 있지 않은 string이어야 합니다")
        if self.kind != "factor":
            raise ValueError("FactorProjection.kind가 유효하지 않습니다")


@dataclass(frozen=True, slots=True)
class GraphProjection:
    """Node와 directed edge 구조를 보존한다."""

    depth: int = 1
    scope: str = "data"
    kind: Literal["graph"] = "graph"

    def __post_init__(self) -> None:
        if type(self.depth) is not int or self.depth <= 0:
            raise ValueError("GraphProjection.depth는 양의 int여야 합니다")
        if type(self.scope) is not str or not self.scope.strip():
            raise ValueError("GraphProjection.scope는 비어 있지 않은 string이어야 합니다")
        if self.kind != "graph":
            raise ValueError("GraphProjection.kind가 유효하지 않습니다")


@dataclass(frozen=True, slots=True)
class NarrativeProjection:
    """문서와 narrative text를 evidence-bearing record로 투영한다."""

    kind: Literal["narrative"] = "narrative"

    def __post_init__(self) -> None:
        if self.kind != "narrative":
            raise ValueError("NarrativeProjection.kind가 유효하지 않습니다")


@dataclass(frozen=True, slots=True)
class ResourceProjection:
    """Payload 대신 revision-fixed resource locator를 반환한다."""

    includePayload: bool = False
    kind: Literal["resource"] = "resource"

    def __post_init__(self) -> None:
        if type(self.includePayload) is not bool:
            raise TypeError("ResourceProjection.includePayload는 bool이어야 합니다")
        if self.kind != "resource":
            raise ValueError("ResourceProjection.kind가 유효하지 않습니다")


Projection = (
    NativeProjection | RecordsProjection | FactorProjection | GraphProjection | NarrativeProjection | ResourceProjection
)


@dataclass(frozen=True, slots=True)
class UniverseSelection:
    """시장 전체 또는 명시 entity 집합을 고정하는 query selector.

    ``listed``는 현재 상장 universe, ``allKnown``은 상장폐지 포함 전체 이력,
    ``explicit``은 ``MARKET:ID`` 형태의 직접 목록을 뜻한다. 현재 시점 이외의
    membership을 실제로 제공하지 못하는 owner는 실행 전에 fail closed한다.
    """

    markets: tuple[str, ...] = ("KR", "US")
    membership: Literal["listed", "allKnown", "explicit"] = "listed"
    explicitIds: tuple[str, ...] = ()
    asOf: str | None = None

    def __post_init__(self) -> None:
        _requireStringTuple(self.markets, "UniverseSelection.markets")
        _requireStringTuple(self.explicitIds, "UniverseSelection.explicitIds")
        if self.asOf is not None and (type(self.asOf) is not str or not self.asOf.strip()):
            raise ValueError("UniverseSelection.asOf는 비어 있지 않은 string이어야 합니다")
        if self.membership not in {"listed", "allKnown", "explicit"}:
            raise ValueError("universe membership이 유효하지 않습니다")
        markets = tuple(sorted({str(market).strip().upper() for market in self.markets if str(market).strip()}))
        parsed: set[tuple[str, str]] = set()
        for raw in self.explicitIds:
            market, separator, entityId = str(raw).strip().partition(":")
            market = market.strip().upper()
            entityId = entityId.strip()
            if not separator or not market or not entityId or ":" in entityId:
                raise ValueError("explicitIds는 MARKET:ID 형식이어야 합니다")
            parsed.add((market, entityId))
        if self.membership == "explicit" and not parsed:
            raise ValueError("explicit universe에는 explicitIds가 필요합니다")
        if self.membership == "explicit":
            markets = tuple(sorted({market for market, _ in parsed}))
        if not markets:
            markets = tuple(sorted({market for market, _ in parsed}))
        if not markets:
            raise ValueError("universe markets가 비었습니다")
        outside = tuple(f"{market}:{entityId}" for market, entityId in parsed if market not in markets)
        if outside:
            raise ValueError("explicitIds의 market이 universe markets 밖에 있습니다")
        object.__setattr__(self, "markets", markets)
        object.__setattr__(self, "explicitIds", tuple(f"{market}:{entityId}" for market, entityId in sorted(parsed)))


@dataclass(frozen=True, slots=True)
class DataRequest:
    """한 query 안에서 asset 하나와 원하는 view를 결박한다."""

    assetId: str
    requestId: str | None = None
    projection: Projection | None = None
    subjects: tuple[str, ...] = ()
    measures: tuple[str, ...] = ()
    universe: UniverseSelection | None = None
    time: TimeContext | None = None
    params: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if type(self.assetId) is not str or not self.assetId.strip():
            raise ValueError("assetId가 비었습니다")
        if self.requestId is not None and (type(self.requestId) is not str or not self.requestId.strip()):
            raise ValueError("requestId는 비어 있을 수 없습니다")
        if self.projection is not None and not isinstance(
            self.projection,
            (
                NativeProjection,
                RecordsProjection,
                FactorProjection,
                GraphProjection,
                NarrativeProjection,
                ResourceProjection,
            ),
        ):
            raise TypeError("DataRequest.projection이 유효하지 않습니다")
        _requireStringTuple(self.subjects, "DataRequest.subjects")
        _requireStringTuple(self.measures, "DataRequest.measures")
        if not isinstance(self.params, Mapping):
            raise TypeError("DataRequest.params는 mapping이어야 합니다")
        _requireJsonTree(self.params, "DataRequest.params")
        if self.subjects and self.universe is not None:
            raise ValueError("DataRequest는 subjects와 universe를 동시에 사용할 수 없습니다")


@dataclass(frozen=True, slots=True)
class CatalogQuery:
    """Metadata-only asset catalog filter."""

    layers: tuple[str, ...] = ()
    owners: tuple[str, ...] = ()
    kinds: tuple[str, ...] = ()
    search: str | None = None
    includeHidden: bool = True
    includeOutOfScope: bool = True

    def __post_init__(self) -> None:
        for name in ("layers", "owners", "kinds"):
            _requireStringTuple(getattr(self, name), f"CatalogQuery.{name}")
        if self.search is not None and type(self.search) is not str:
            raise TypeError("CatalogQuery.search는 string이어야 합니다")
        if type(self.includeHidden) is not bool or type(self.includeOutOfScope) is not bool:
            raise TypeError("CatalogQuery include flag는 bool이어야 합니다")


@dataclass(frozen=True, slots=True)
class DataQuery:
    """Asset materialization과 projection을 한 번에 고정하는 query."""

    subjects: tuple[str, ...] = ()
    measures: tuple[str, ...] = ()
    universe: UniverseSelection | None = None
    projection: Projection = field(default_factory=NativeProjection)
    time: TimeContext | None = None
    params: Mapping[str, Any] = field(default_factory=dict)
    requests: tuple[DataRequest, ...] = ()
    budget: QueryBudget = field(default_factory=QueryBudget)
    completeness: Literal["allowPartial", "requireComplete"] = "allowPartial"
    lineage: Literal["summary", "full"] = "summary"
    materialization: MaterializationDirective = field(default_factory=MaterializationDirective)
    continuation: str | None = field(default=None, repr=False)

    def _validateContinuation(self, token: str) -> None:
        if not isinstance(token, str) or not token.strip():
            raise ValueError("continuation token이 비었습니다")
        hasOverride = bool(
            self.subjects
            or self.measures
            or self.universe is not None
            or self.time is not None
            or self.params
            or self.requests
            or not isinstance(self.projection, NativeProjection)
            or self.budget != QueryBudget()
            or self.completeness != "allowPartial"
            or self.lineage != "summary"
            or self.materialization != MaterializationDirective()
        )
        if hasOverride:
            raise ValueError("continuation query는 저장된 원 질의를 덮어쓸 수 없습니다")

    def __post_init__(self) -> None:
        _requireStringTuple(self.subjects, "DataQuery.subjects")
        _requireStringTuple(self.measures, "DataQuery.measures")
        if not isinstance(self.requests, tuple) or any(not isinstance(item, DataRequest) for item in self.requests):
            raise TypeError("DataQuery.requests는 DataRequest tuple이어야 합니다")
        if not isinstance(
            self.projection,
            (
                NativeProjection,
                RecordsProjection,
                FactorProjection,
                GraphProjection,
                NarrativeProjection,
                ResourceProjection,
            ),
        ):
            raise TypeError("DataQuery.projection이 유효하지 않습니다")
        if not isinstance(self.params, Mapping):
            raise TypeError("DataQuery.params는 mapping이어야 합니다")
        _requireJsonTree(self.params, "DataQuery.params")
        if not isinstance(self.budget, QueryBudget):
            raise TypeError("budget은 QueryBudget이어야 합니다")
        if not isinstance(self.materialization, MaterializationDirective):
            raise TypeError("materialization은 MaterializationDirective여야 합니다")
        if self.continuation is not None:
            self._validateContinuation(self.continuation)
        if self.subjects and self.universe is not None:
            raise ValueError("DataQuery는 subjects와 universe를 동시에 사용할 수 없습니다")
        if len(self.subjects) > self.budget.maxSubjects:
            raise ValueError("subjects가 query budget을 초과했습니다")
        querySubjects = set(self.subjects) | {subject for request in self.requests for subject in request.subjects}
        if len(querySubjects) > self.budget.maxSubjects:
            raise ValueError("request subjects가 query budget을 초과했습니다")
        if len(self.requests) > self.budget.maxAssets:
            raise ValueError("requests가 query budget을 초과했습니다")
        explicitIds = [request.requestId for request in self.requests if request.requestId is not None]
        if len(explicitIds) != len(set(explicitIds)):
            raise ValueError("requestId는 query 안에서 고유해야 합니다")
        if self.completeness not in {"allowPartial", "requireComplete"}:
            raise ValueError("completeness가 유효하지 않습니다")
        if self.lineage not in {"summary", "full"}:
            raise ValueError("lineage가 유효하지 않습니다")


@dataclass(frozen=True, slots=True)
class AssetRef:
    """Stable logical asset와 현재 descriptor version의 결합."""

    assetId: str
    assetVersionId: str


@dataclass(frozen=True, slots=True)
class DataAssetDescriptor:
    """Owner가 선언하고 Workbench가 검증한 metadata-only asset."""

    assetId: str
    assetVersionId: str
    owner: str
    layer: str
    kind: str
    label: str
    description: str
    sourceRef: str
    queryable: bool
    hidden: bool = False
    visibility: str = "LOCAL"
    licenseRef: str | None = None
    temporalSupport: tuple[str, ...] = ("latest",)
    executorKind: str = "catalog"
    executorAxis: str | None = None
    executorModule: str | None = None
    executorAttribute: str | None = None
    subjectParam: str | None = None
    measureParam: str | None = None
    validTimeParam: str | None = None
    knowledgeTimeParam: str | None = None
    selectorKind: Literal["none", "subject", "measure"] = "none"
    selectorRequired: bool = False
    concurrencyGroup: str | None = None
    executionMode: Literal[
        "ownerBulk",
        "ownerBatch",
        "subjectFanout",
        "resourceCompanyShard",
        "resourceBulk",
        "unsupported",
    ] = "unsupported"
    universeKind: str = "none"
    universeMarkets: tuple[str, ...] = ()
    marketParam: str | None = None
    marketUnits: tuple[tuple[str, str], ...] = ()
    metadata: tuple[tuple[str, Any], ...] = ()

    def __post_init__(self) -> None:
        if self.visibility not in {"PUBLIC", "LOCAL", "PRIVATE"}:
            raise ValueError("asset visibility가 유효하지 않습니다")
        if type(self.queryable) is not bool or type(self.hidden) is not bool:
            raise TypeError("asset queryable과 hidden은 bool이어야 합니다")
        if self.visibility == "PRIVATE" and self.queryable:
            raise ValueError("PRIVATE asset은 queryable일 수 없습니다")


@dataclass(frozen=True, slots=True)
class DataGap:
    """결손과 차단을 0이나 빈 성공으로 바꾸지 않는 machine-readable gap."""

    code: str
    message: str
    assetId: str | None = None
    subject: str | None = None
    systemic: bool = False
    requestId: str | None = None


@dataclass(frozen=True, slots=True)
class Coverage:
    """요청 asset과 partition의 처리 성적표."""

    requestedAssets: int
    resolvedAssets: int
    succeededPartitions: int
    failedPartitions: int


@dataclass(frozen=True, slots=True)
class UniverseCoverage:
    """Asset, selector, market별 universe 실행과 실제 entity coverage."""

    requestId: str
    assetId: str
    market: str
    provider: str | None
    executionMode: str
    snapshotId: str | None
    selector: tuple[tuple[str, str], ...]
    requestedEntities: int
    returnedEntities: int
    matchedEntities: int
    missingEntities: int
    extraEntities: int
    status: Literal["complete", "partial", "failed", "unverified"]
    missingSample: tuple[str, ...] = ()
    gapCodes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DataLineage:
    """OpenLineage의 run, job, dataset 관계를 따르는 경량 계보 facet."""

    runId: str
    jobName: str
    datasetId: str
    datasetVersionId: str
    sourceRefs: tuple[str, ...]
    evidenceRefs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QualityAssertion:
    """Data partition에 결박된 검증 가능한 품질 판정."""

    assertionId: str
    success: bool | None
    severity: Literal["info", "warning", "error"]
    expected: str
    observed: str
    assetId: str


@dataclass(frozen=True, slots=True)
class DataPartition:
    """서로 다른 native schema를 무손실로 분리하는 result partition."""

    asset: AssetRef
    projectionKind: str
    data: Any
    schema: tuple[tuple[str, str], ...]
    rowCount: int
    truncated: bool
    selector: tuple[tuple[str, str], ...]
    temporalStatus: str
    lineageRefs: tuple[str, ...]
    requestId: str | None = None
    lineage: DataLineage | None = None
    qualityAssertions: tuple[QualityAssertion, ...] = ()
    contentHash: str | None = None

    def toPolars(self) -> pl.DataFrame:
        """Partition data를 외부 분석에 바로 쓰는 Polars DataFrame으로 변환한다.

        Capabilities:
            native DataFrame은 복사 없이 반환하고 record와 mapping은 표로 정규화한다.

        Args:
            없음.

        Returns:
            Polars DataFrame.

        Raises:
            TypeError: Arrow-compatible table로 표현할 수 없는 값일 때.

        Example:
            ``result.partitions[0].toPolars()``.

        Guide:
            factor와 narrative projection은 이미 canonical table이므로 그대로 반환된다.

        SeeAlso:
            ``toArrow``.

        AIContext:
            이 변환은 의미 projection이 아니라 외부 transport adapter다.
        """
        import polars as pl

        if isinstance(self.data, pl.DataFrame):
            return self.data
        if isinstance(self.data, Mapping):
            return pl.DataFrame([dict(self.data)], strict=False)
        if isinstance(self.data, (list, tuple)):
            if not self.data:
                return pl.DataFrame()
            if all(isinstance(item, Mapping) for item in self.data):
                return pl.DataFrame([dict(item) for item in self.data], strict=False)
        raise TypeError(f"{self.projectionKind} partition을 표로 변환할 수 없습니다")

    def toArrow(self) -> pa.Table:
        """Partition을 Arrow Table로 변환한다.

        Capabilities:
            Arrow IPC와 Flight가 소비할 수 있는 columnar transport를 제공한다.

        Args:
            없음.

        Returns:
            PyArrow Table.

        Raises:
            TypeError: partition이 표 형태가 아닐 때.

        Example:
            ``result.partitions[0].toArrow()``.

        Guide:
            zero-copy 가능 여부는 Polars column dtype에 따른다.

        SeeAlso:
            ``toPolars``.

        AIContext:
            Arrow는 transport이며 lineage와 quality 의미를 대체하지 않는다.
        """
        return self.toPolars().to_arrow()

    def iterArrowBatches(
        self,
        *,
        maxRows: int = 65_536,
        maxBytes: int = 8 * 1024 * 1024,
    ) -> Iterator[pa.RecordBatch]:
        """Partition을 row와 byte 상한이 있는 Arrow RecordBatch로 순회한다.

        Args:
            maxRows: batch 하나의 최대 행 수.
            maxBytes: batch 하나의 최대 Arrow logical byte 수.

        Returns:
            원래 행 순서를 보존하는 bounded RecordBatch iterator.

        Raises:
            ValueError: 예산이 양수가 아니거나 한 행이 maxBytes보다 클 때.

        Example:
            ``for batch in partition.iterArrowBatches(): consume(batch)``.

        Guide:
            외부 프로세스 전송 시 전체 partition을 다시 합치지 않고 순차 소비한다.

        SeeAlso:
            ``DataResult.iterArrowBatches``와 ``toArrow``.

        AIContext:
            이 메서드는 materialized partition의 transport adapter다. 원천 paging은
            query continuation owner가 별도로 책임진다.
        """
        if maxRows <= 0 or maxBytes <= 0:
            raise ValueError("Arrow batch 예산은 양수여야 합니다")
        table = self.toArrow()
        for sourceBatch in table.to_batches(max_chunksize=maxRows):
            offset = 0
            while offset < sourceBatch.num_rows:
                remaining = sourceBatch.slice(offset)
                if remaining.nbytes <= maxBytes:
                    yield remaining
                    break
                low = 0
                high = remaining.num_rows
                while low < high:
                    middle = (low + high + 1) // 2
                    if remaining.slice(0, middle).nbytes <= maxBytes:
                        low = middle
                    else:
                        high = middle - 1
                if low == 0:
                    raise ValueError("Arrow 한 행이 maxBytes를 초과했습니다")
                yield remaining.slice(0, low)
                offset += low


@dataclass(frozen=True, slots=True)
class DataCatalogResult:
    """Catalog axis의 immutable result."""

    status: str
    assets: tuple[DataAssetDescriptor, ...]
    snapshotId: str
    coverage: Coverage
    gaps: tuple[DataGap, ...] = ()


@dataclass(frozen=True, slots=True)
class DataResult:
    """Query data와 provenance를 같은 snapshot에 결박한 result envelope."""

    status: str
    partitions: tuple[DataPartition, ...]
    assets: tuple[AssetRef, ...]
    snapshotId: str
    contractHash: str
    coverage: Coverage
    gaps: tuple[DataGap, ...]
    lineageRefs: tuple[str, ...]
    executionReceipts: tuple[str, ...]
    continuation: str | None = field(default=None, repr=False)
    qualityAssertions: tuple[QualityAssertion, ...] = ()
    universeSnapshotId: str | None = None
    universeCoverage: tuple[UniverseCoverage, ...] = ()
    dataSnapshotId: str | None = None
    materializationReceipt: Mapping[str, Any] | None = None

    def byRequest(self, requestId: str) -> tuple[DataPartition, ...]:
        """혼합 query 결과에서 request ID에 해당하는 partition만 반환한다."""

        return tuple(partition for partition in self.partitions if partition.requestId == requestId)

    def iterPages(
        self,
        *,
        maxPages: int = 10_000,
        deadline: float | None = None,
        checkpoint: Any = None,
    ) -> Iterator[DataResult]:
        """현재 page부터 continuation chain 끝까지 lazy 순회한다.

        한 번 받은 ``DataResult``에서 시작해 사용자가 token 재호출 loop를 작성하지 않아도 된다.
        각 원천 page는 기존 row, byte, shard 상한을 유지하며 전체 결과를 RAM에 합치지 않는다.
        """

        import importlib

        iterator = getattr(importlib.import_module("dartlab.dataHub.paging.scan"), "iterDataResultPages")
        return iterator(
            self,
            maxPages=maxPages,
            deadline=deadline,
            checkpoint=checkpoint,
        )

    def iterAllArrowBatches(
        self,
        *,
        maxPages: int = 10_000,
        deadline: float | None = None,
        checkpoint: Any = None,
        maxRows: int = 65_536,
        maxBytes: int = 8 * 1024 * 1024,
    ) -> Iterator[tuple[str, pa.RecordBatch]]:
        """Continuation chain 전체를 bounded Arrow batch 한 흐름으로 순회한다."""

        import importlib

        iterator = getattr(importlib.import_module("dartlab.dataHub.paging.scan"), "iterDataArrowBatches")
        return iterator(
            self,
            maxPages=maxPages,
            deadline=deadline,
            checkpoint=checkpoint,
            maxRows=maxRows,
            maxBytes=maxBytes,
        )

    def toArrow(self) -> dict[str, pa.Table]:
        """표 형태 partition을 request-aware Arrow table mapping으로 변환한다.

        Capabilities:
            외부 프로세스가 혼합 query를 한 번 받은 뒤 view별 Arrow table로 바로 사용하게 한다.

        Args:
            없음.

        Returns:
            request ID와 selector가 결합된 stable key의 Arrow table mapping.

        Raises:
            없음. 표 형태가 아닌 partition은 mapping에서 제외한다.

        Example:
            ``tables = result.toArrow()``.

        Guide:
            graph와 resource locator는 native mapping으로 쓰고 표 projection만 Arrow로 변환한다.

        SeeAlso:
            ``DataPartition.toArrow``와 ``byRequest``.

        AIContext:
            mapping key는 한 result 안에서만 partition을 식별하며 asset identity를 대체하지 않는다.
        """
        tables = {}
        for index, partition in enumerate(self.partitions):
            if partition.projectionKind in {"graph", "resource"}:
                continue
            try:
                table = partition.toArrow()
            except TypeError:
                continue
            requestKey = partition.requestId or partition.asset.assetId
            selectorKey = ",".join(f"{key}={value}" for key, value in partition.selector)
            key = f"{requestKey}:{selectorKey}" if selectorKey else requestKey
            if key in tables:
                key = f"{key}:{index}"
            tables[key] = table
        return tables

    def iterArrowBatches(
        self,
        *,
        maxRows: int = 65_536,
        maxBytes: int = 8 * 1024 * 1024,
    ) -> Iterator[tuple[str, pa.RecordBatch]]:
        """표 형태 partition을 stable key와 bounded Arrow batch로 순회한다.

        Args:
            maxRows: batch 하나의 최대 행 수.
            maxBytes: batch 하나의 최대 Arrow logical byte 수.

        Returns:
            ``(partitionKey, RecordBatch)`` iterator.

        Raises:
            ValueError: batch 예산이 유효하지 않거나 한 행이 byte 상한보다 클 때.

        Example:
            ``for key, batch in result.iterArrowBatches(): consume(key, batch)``.

        Guide:
            key 규칙은 ``toArrow``와 같고 graph와 resource locator는 제외한다.

        SeeAlso:
            ``DataPartition.iterArrowBatches``와 ``toArrow``.

        AIContext:
            외부 factor store, Arrow IPC, Flight adapter가 partition 전체 concat 없이
            결과를 전달하는 transport surface다.
        """
        used: set[str] = set()
        for index, partition in enumerate(self.partitions):
            if partition.projectionKind in {"graph", "resource"}:
                continue
            requestKey = partition.requestId or partition.asset.assetId
            selectorKey = ",".join(f"{key}={value}" for key, value in partition.selector)
            baseKey = f"{requestKey}:{selectorKey}" if selectorKey else requestKey
            key = f"{baseKey}:{index}" if baseKey in used else baseKey
            used.add(key)
            try:
                batches = partition.iterArrowBatches(maxRows=maxRows, maxBytes=maxBytes)
                for batch in batches:
                    yield key, batch
            except TypeError:
                continue


def projectionKind(projection: Projection) -> str:
    """Projection instance의 stable discriminator를 반환한다."""

    return projection.kind
