"""Optional Apple MLX speech helper. Invoked with a locally cached voice-design model."""
import sys, json, math
from pathlib import Path
import numpy as np
import mlx.core as mx
from mlx_audio.tts.utils import load_model
from mlx_audio.audio_io import write
root=Path.cwd()
model=load_model(sys.argv[1])
for i,text in enumerate(json.load(sys.stdin)):
    if text is None: continue
    mx.random.seed(94)
    sentences=[]
    for packet in model.generate(text=text,lang_code="Chinese",instruct="年轻女声，清晰亲切标准普通话，短视频生活口播，一气呵成，语速适中自然，不拖长音。",
                 max_tokens=min(460,len(text)*6+58),temperature=.63,top_p=.88,verbose=False):
        sentences.append(np.array(packet.audio).flatten())
    sound=np.concatenate(sentences)
    if not np.isfinite(sound).all() or len(sound)<packet.sample_rate*.18:raise ValueError("empty voice")
    write(str(root/f"line{i}.wav"),sound,packet.sample_rate,format="wav")

