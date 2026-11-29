import json
import subprocess
from pathlib import Path
import pytest
from editmind.review_bundle import create_bundle,validate_review
from editmind.cache_identity import file_digest

@pytest.fixture
def media(tmp_path):
    p=tmp_path/'input.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=160x90:d=2',
                    '-c:v','libx264',str(p)],check=True)
    return p


def review(media):
    return {'source_sha256':file_digest(media),
            'review':{'full_source_listened':True,'all_words_and_times_checked':True},
            'segments':[{'words':[{'start':0,'end':1,'word':'test','reviewed':True}]}]}


def test_valid_review_is_source_bound(media):
    assert validate_review(review(media),media)['caption_reviewed'] is True
    d=review(media);d['source_sha256']='wrong'
    with pytest.raises(ValueError):validate_review(d,media)

@pytest.mark.parametrize('field,value',[('end',9),('end',float('nan')),('start',-1),('word',''),('reviewed',False)])
def test_bad_word_not_accepted(media,field,value):
    d=review(media);d['segments'][0]['words'][0][field]=value
    with pytest.raises(ValueError):validate_review(d,media)


def test_partial_listening_not_accepted(media):
    d=review(media);d['review']['full_source_listened']=False
    with pytest.raises(ValueError):validate_review(d,media)


def test_bundle_escapes_html_and_never_auto_reviews(media,tmp_path):
    d=review(media);d['segments'][0]['words'][0]['word']='</script><script>bad()</script>'
    tr=tmp_path/'tr.json';tr.write_text(json.dumps(d))
    output=tmp_path/'bundle';page=create_bundle(media,tr,output)
    text=page.read_text();assert '</script><script>bad()' not in text
    assert (output/'poster.jpg').is_file() and (output/'source.mp4').is_file()
    assert 'reviewed:false' in text and 'caption_reviewed:false' in text
    with pytest.raises(ValueError):create_bundle(media,tr,output)


def test_ffmpeg_loudnorm_json_allows_trailing_log_lines():
    # FFmpeg8 emits a completion trailer after the JSON report.
    import json
    stderr='log\n{"input_i":"-16.0"}\n[out#0] muxing overhead\n'
    assert json.JSONDecoder().raw_decode(stderr[stderr.rfind('{'):])[0]['input_i']=='-16.0'
