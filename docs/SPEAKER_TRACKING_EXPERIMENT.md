# Speaker tracking experiment

Status: diagnostic only. Not wired into production crops.

`editmind/face_guard.py` protects a face envelope with head margins and a
1.25x zoom cap. Missing detections preserve the original frame. Bundled
Haar cascades missed the foreground face on nb3 despite high any-face
coverage. That detector must not drive production crops.

`editmind/speaker_evidence.py` uses YuNet face landmarks to align lower-face
patches. Mouth-region motion minus upper-face motion is gated by audio RMS.
It returns unknown for silence, low motion and competing motion. This is a
heuristic, not a trained active-speaker model. Hand occlusion, chewing,
laughter, head movement and track fragmentation remain failure cases.

On the 53.6s nb3 test, YuNet found two face boxes at all 322 sampled frames.
That is detection coverage, not speaker accuracy. 260/322 samples were
unknown. Face ID fragmentation is visible later in the clip. No automatic
speaker crop has been shipped from this experiment.

## Local diagnostic

The YuNet 2023mar model is MIT licensed, including files in its directory:
https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE

Download the model and its LICENSE from that official directory into
`assets/library/weights/yunet/` as `model.onnx` and `LICENSE`, then run:

```
python -m editmind.speaker_evidence clip.mp4 assets/library/weights/yunet/model.onnx evidence.json
```

Media and model weights remain outside git. All processing is local.
