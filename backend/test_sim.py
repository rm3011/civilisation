import pickle,numpy as np
from sim import World
def test_world():
    assert np.array_equal(World(3).terrain,World(3).terrain)
def test_learning_and_long_run():
    w=World(2); h=w.humans[1]; before=h["net"].w[2].copy()
    for _ in range(2000): w.step()
    assert not np.array_equal(before,h["net"].w[2])
    assert all(np.isfinite(a).all() for p in w.humans.values() for a in p["net"].w)
    print("births",w.births,"deaths",w.deaths,"alive",len(w.humans))
    assert pickle.loads(pickle.dumps(w)).tick==w.tick
