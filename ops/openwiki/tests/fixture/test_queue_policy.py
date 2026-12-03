from queue_policy import eligible_to_enqueue

def test_limits():
    assert not eligible_to_enqueue(-1)
    assert eligible_to_enqueue(0)
    assert eligible_to_enqueue(6)
    assert not eligible_to_enqueue(7)
