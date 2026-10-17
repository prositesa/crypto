from tests.unit.marketdata.test_publisher import EarlyProofs, silent_world, top_input, ETH
early = EarlyProofs()
world = silent_world(early)
print(top_input(world, ETH).state)
del world.proofs[ETH]
print("closure", world.publisher._proofs(ETH), id(world.proofs))
