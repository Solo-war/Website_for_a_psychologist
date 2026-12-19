def test_reportlab_and_matplotlib_importable():
    import reportlab
    import matplotlib

    assert reportlab is not None
    assert matplotlib is not None
