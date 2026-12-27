"""EDGAR OpenAPI facade (compat shim).

from dartlab import OpenEdgar

e = OpenEdgar()
aapl = e("AAPL")

aapl.info()
aapl.filings(forms=["10-K", "10-Q"])
aapl.companyFactsJson()
aapl.saveDocs()
aapl.saveFinance()

NOTE: OpenEdgar 파사드는 gather/edgar 로 이관(SEC fetch 전담) — 본 패키지는 lazy
``__getattr__`` re-export shim(providers↛gather module-level 회피). 공개명
``dartlab.OpenEdgar`` 보존.
"""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from dartlab.core.pluginDiscovery import compatibilityAttribute

__all__ = ["OpenEdgar", "OpenEdgarCompany"]

if TYPE_CHECKING:
    from dartlab.core.edgarClient import OpenEdgar, OpenEdgarCompany
else:
    __getattr__ = partial(compatibilityAttribute, __name__, public=__all__)
