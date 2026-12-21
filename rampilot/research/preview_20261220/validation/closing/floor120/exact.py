import numpy as np, os

from score import mm
import csv

results = []

for l in open("floor120/list.txt"):
    r, g, t, e, j = l.split()
    if g != "bend":
        continue
    x = np.load(os.environ["QB"] + "/inc_00000" + r + ".npz")
    a = x["data"][int(j) + 60 : int(j) + 3060]
    q = mm(a[:, list(x["cols"]).index("des")], 100)
    ext = (abs(q) > 0.15) & (np.gradient(abs(q)) * 100 < -0.08)
    for m in (0, 1):
        z = [
            np.load("floor120/held_%d_%d_%.1f_22.npy" % (float(t), m, k))
            for k in (0.5, 0.6, 0.7)
        ]
        yy = np.array([np.interp(a[:, 0] - float(t), v[:, 0], v[:, 1]) for v in z])
        results.append(
            [
                int(float(t)),
                m,
                int(ext.sum()),
                *(np.sign(q) * yy * 100)[:, ext].max(axis=1),
            ]
        )
        print(
            int(float(t)),
            m,
            ext.sum(),
            np.corrcoef(q, np.interp(a[:, 0] - float(t), z[0][:, 0], z[0][:, 8]))[
                0, 1
            ].round(3),
            np.round((np.sign(q) * yy * 100)[:, ext].max(axis=1), 2),
        )
with open("floor120/exits_exact.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["case", "mask", "ticks", "k50", "k60", "k70"])
    w.writerows(results)
