from editmind.speaker_evidence import choose_candidate


def test_silence_stays_unknown_despite_face_motion():
    assert choose_candidate([{'id':1,'score':.1}],-60) is None


def test_ambiguous_motion_stays_unknown():
    assert choose_candidate([{'id':1,'score':.05},{'id':2,'score':.04}],-25) is None


def test_motion_and_audio_needed_together():
    assert choose_candidate([{'id':1,'score':.001}],-20) is None
    assert choose_candidate([{'id':2,'score':.06},{'id':1,'score':.01}],-25)==2
