"""문단 유사도 입력과 벡터 파일 처리 검증."""

from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from dartlab.providers.dart.search import semanticIndex as semantic

pytestmark = pytest.mark.unit


def testMaskedMeanUsesOnlyModelInputs():
    ids = [101, 102, 1]
    tokenizer = Mock()
    tokenizer.encode.return_value = SimpleNamespace(ids=ids, attention_mask=[1, 1, 0], type_ids=[0, 0, 0])
    model = Mock()
    model.get_inputs.return_value = [SimpleNamespace(name=n) for n in ("input_ids", "attention_mask")]
    hidden = np.zeros((1, 3, 384), dtype=np.float32)
    hidden[0, 0, 0], hidden[0, 1, 1], hidden[0, 2, 2] = 3, 4, 99
    model.run.return_value = [hidden]
    ranker = semantic._PassageRanker(tokenizer, model)
    vector = next(ranker.embed(["query: 매출"]))
    tokenizer.encode.assert_called_once_with("query: 매출")
    assert set(model.run.call_args.args[1]) == {"input_ids", "attention_mask"}
    np.testing.assert_array_equal(model.run.call_args.args[1]["input_ids"], [ids])
    np.testing.assert_allclose(vector[:3], [0.6, 0.8, 0.0])
    assert vector.dtype == np.float32
    model.run.return_value = [np.zeros_like(hidden)]
    with pytest.raises(ValueError, match="벡터"):
        next(ranker.embed(["passage: 본문"]))


def testReadOnlyMappingRejectsStaleMetadataAndReleasesFile(tmp_path):
    path = tmp_path / "shard.f32"
    data = np.arange(semantic._DIM * 2, dtype=np.float32)
    path.write_bytes(data.tobytes())
    with semantic._readVectors(path, 2) as vectors:
        assert not vectors.flags.writeable
        np.testing.assert_array_equal(vectors[1], data[semantic._DIM :])
    with pytest.raises(ValueError, match="크기"):
        with semantic._readVectors(path, 3):
            pytest.fail("파일 길이 확인 전 조회가 시작됐습니다.")
    path.unlink()
