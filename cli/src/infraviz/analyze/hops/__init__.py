"""HopEvaluator registry (SPEC §7.7). Planners look evaluators up by hop id."""

from __future__ import annotations

from infraviz.analyze.hops.base import HopEvaluator
from infraviz.analyze.hops.lb import (
    LbPublicNode,
    Listener,
    ListenerRuleCondition,
    RdsPublicEndpoint,
    TargetResolution,
    WeightedForward,
)
from infraviz.analyze.hops.network import (
    NaclInbound,
    NaclReturn,
    PublicAddress,
    RouteToInternet,
    SecurityGroup,
)

EVALUATORS: dict[str, HopEvaluator] = {
    e.hop_id: e
    for e in (
        PublicAddress(),
        RouteToInternet(),
        NaclInbound(),
        NaclReturn(),
        SecurityGroup(),
        LbPublicNode(),
        Listener(),
        ListenerRuleCondition(),
        WeightedForward(),
        TargetResolution(),
        RdsPublicEndpoint(),
    )
}
