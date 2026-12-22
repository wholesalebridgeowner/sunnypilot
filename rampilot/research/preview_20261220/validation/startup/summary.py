import numpy as np

for r in ("46f", "470", "471", "472"):
    a = np.load("startup162/" + r + ".npz")
    z = a["rows"]
    c = a["cache"]
    k = z[:, 2]
    s = z[:, 8] * 2.23694
    assist = z[:, 11]
    dx = np.diff(k, prepend=k[0])
    j = (s >= 62) & (s <= 81) & (assist == 1)
    print(
        r,
        "cache unique",
        len(np.unique(c[:, 1])),
        "highway",
        sum(j),
        np.round(np.median(z[j][:, [2, 3, 4, 13]], 0), 4) if any(j) else None,
        "before first",
        k[np.argmax(j)] if j.any() else None,
        "last",
        k[len(k) - 1 - np.argmax(j[::-1])] if j.any() else None,
    )
    if r == "472":
        for i in range(40, 48):
            h = z[:, 0] == i
            print(
                i,
                k[h][-1].round(6),
                s[h].max().round(2),
                sum(assist[h]),
                dx[h & (assist == 1)].sum().round(5),
                dx[h & (assist == 0)].sum().round(5),
            )
        for j in np.argsort(abs(dx))[-5:]:
            print("peak", z[j, [0, 1, 2, 8, 9, 11]].round(4), dx[j].round(4))
        for j in (k > 1.05, k > 1.10, k > 1.15):
            ix = np.argmax(j)
            print("cross", z[ix, [0, 1, 2, 8, 9, 10, 11]].round(3))
