"""Video para evaluadores humanos: el segmento original de 5 min solo con la línea de conteo (sin anotaciones del modelo)."""
import json
import subprocess
import sys
from pathlib import Path

import cv2

src, out = Path(sys.argv[1]), Path(sys.argv[2])
sc = json.loads((Path(__file__).with_name("scenes") / "20230908_v2.json").read_text())
(a, b) = map(tuple, sc["gates"]["principal"])
cap = cv2.VideoCapture(str(src))
fps = cap.get(cv2.CAP_PROP_FPS) or 20
ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1280x720", "-r", str(fps),
                       "-i", "-", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "25", "-pix_fmt", "yuv420p",
                       "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
n, frame = 0, None
while True:
    ok, im = cap.read()
    if not ok:
        break
    cv2.line(im, a, b, (0, 0, 0), 5, cv2.LINE_AA)
    cv2.line(im, a, b, (40, 40, 255), 3, cv2.LINE_AA)
    cv2.putText(im, "LINEA DE CONTEO", (a[0] + 10, a[1] - 12), 0, 0.6, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(im, "LINEA DE CONTEO", (a[0] + 10, a[1] - 12), 0, 0.6, (40, 40, 255), 2, cv2.LINE_AA)
    frame = im
    ff.stdin.write(im.tobytes())
    n += 1
for _ in range(max(0, int(300 * fps) - n)):  # completar 5 min exactos
    ff.stdin.write(frame.tobytes())
ff.stdin.close()
ff.wait()
print("ok", out.name)
