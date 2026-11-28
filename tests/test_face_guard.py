from editmind.face_guard import safe_crop


def test_unknown_faces_preserve_full_frame():
    assert safe_crop(1280,720,[],0)[0] == [0,0,1280,720]


def test_edge_head_preserves_full_frame():
    assert safe_crop(1280,720,[[10,5,200,200]],1)[0] == [0,0,1280,720]


def test_zoom_is_capped_and_headroom_included():
    x,y,w,h=safe_crop(1280,720,[[540,200,140,150]],1)[0]
    assert 1280/w <= 1.25
    assert y <= 110 and y+h >= 410
    assert x <= 491 and x+w >= 729


def test_two_people_protected_not_largest_person_only():
    x,y,w,h=safe_crop(1280,720,[[120,240,100,110],[900,180,150,160]],1)[0]
    assert x <= 85 and x+w >= 1102
