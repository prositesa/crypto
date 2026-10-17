MUTATIONS = [
    Mutation(
        "M32b",
        "MarketSettings accepts a bool or a string for the refresh (both strict switches off)",
        f"{MD}/settings.py",
        [
            'model_config = ConfigDict(frozen=True, extra="forbid", strict=True)',
            "_PositiveInt = Annotated[int, Field(strict=True, gt=0)]",
        ],
        [
            'model_config = ConfigDict(frozen=True, extra="forbid", strict=False)',
            "_PositiveInt = Annotated[int, Field(gt=0)]",
        ],
        HUB_TESTS,
    ),
    Mutation(
        "M45",
        "an estimate with an offset but too much uncertainty is used for the lag",
        f"{MD}/loopmon.py",
        "        uncertainty = None if estimate is None else uncertainty_ms_of(estimate)",
        "        uncertainty = None if estimate is None else 147.0",
        HUB_TESTS,
    ),
    Mutation(
        "M46",
        "the second run of the loop monitor is allowed while the first runs",
        f"{MD}/loopmon.py",
        '        if self._running:\n            raise RuntimeError("the loop lag monitor is already running")\n',
        "",
        HUB_TESTS,
    ),
]
