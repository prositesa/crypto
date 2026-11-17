from scripts.deploy import example as subject
def test_input():
    bound = subject.LIMIT
    actual = subject.verify(bound)
