"""
qm.universe — market lists shared by several models.

    FX       9 currencies vs USD + gold (GC=F futures) — models 08, 09, 10
    INDEX    NQ and ES futures — model 09
    FUNDS    indices, bonds, metals, oil as CFDs (via total-return ETFs) — models 10, 11
"""
from .portfolio import Asset

# cost — spread + commission in bp; rate — country rate in FRED (for carry); inv — USD/XXX quote
FX = [
    Asset("EUR", "EURUSD=X", 1.0, rate="IR3TIB01EZM156N", cls="fx"),
    Asset("GBP", "GBPUSD=X", 1.5, rate="IR3TIB01GBM156N", cls="fx"),
    Asset("AUD", "AUDUSD=X", 1.5, rate="IR3TIB01AUM156N", cls="fx"),
    Asset("NZD", "NZDUSD=X", 2.5, rate="IR3TIB01NZM156N", cls="fx"),
    Asset("JPY", "JPY=X", 1.2, inv=True, rate="IR3TIB01JPM156N", cls="fx"),
    Asset("CAD", "CAD=X", 1.5, inv=True, rate="IR3TIB01CAM156N", cls="fx"),
    Asset("CHF", "CHF=X", 2.0, inv=True, rate="IR3TIB01CHM156N", cls="fx"),
    Asset("NOK", "NOK=X", 5.0, inv=True, rate="IR3TIB01NOM156N", cls="fx"),
    Asset("SEK", "SEK=X", 5.0, inv=True, rate="IR3TIB01SEM156N", cls="fx"),
    Asset("XAU", "GC=F", 3.0, cls="metal"),       # futures: funding is already in the price, no separate carry
]

INDEX = [Asset("NQ", "NQ=F", 1.0, markup=0.025, max_move=0.25, cls="eq"),
         Asset("ES", "ES=F", 1.0, markup=0.025, max_move=0.25, cls="eq")]


def fund(key, sym, cost, cls, markup=0.025):
    """Index / metal / bond CFD via a total-return ETF: longs pay the USD rate + the broker markup."""
    return Asset(key, sym, cost, fund=True, markup=markup, rp=True, cls=cls, max_move=0.3)


FUNDS = [fund("US500", "SPY", 1, "equity"), fund("US100", "QQQ", 1, "equity"), fund("US30", "DIA", 1.5, "equity"),
         fund("US2000", "IWM", 1.5, "equity"), fund("GER40", "EWG", 1.5, "equity"), fund("JP225", "EWJ", 1.5, "equity"),
         fund("UK100", "EWU", 1.5, "equity"), fund("UST10", "IEF", 2, "bonds"), fund("UST30", "TLT", 2, "bonds"),
         fund("XAU", "GLD", 3, "metals"), fund("XAG", "SLV", 5, "metals"), fund("OIL", "USO", 4, "energy")]
