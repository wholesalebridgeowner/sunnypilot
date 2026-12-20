from closed import *
import matplotlib.pyplot as plt


def reference():
    b = rp.d["ref"]
    starts = []
    for i in range(len(b) - 159):
        if starts and i < starts[-1] + 160:
            continue
        x = b[i : i + 160]
        if (
            x[:, 8].min()
            and x[:, 10].min() > 0.65
            and np.max(np.diff(x[:, 0])) < 0.13
            and 60 <= x[:, 11].mean() <= 64
            and max(abs(x[:, 7])) < 1.5
        ):
            starts.append(i)
    z = np.stack([b[i : i + 160] for i in starts])
    print("December 7 GPS", z[:, :, 11].mean(1), "starts", z[:, 0, 0])
    return np.median(
        np.column_stack(
            [
                rp.band(z[:, :, 7] * z[:, :, 11] / 2.23694 * np.pi / 1.8),
                np.ptp(z[:, :, 9], axis=1),
            ]
        ),
        0,
    )


if __name__ == "__main__":
    ref = reference()
    print("Dec 7", ref)
    cases = grid()
    win = list(samples(960, 1140))
    o = simulate(win, cases)
    levels = np.concatenate(
        [rp.band(o["motion"]), np.ptp(o["lane"], axis=-1)[..., None]], axis=-1
    )
    rows = []
    for lag in (3.5, 4, 6, 8):
        ix = np.array([c[0] == lag for c in cases])
        valid = (np.max(abs(o["displacement"][ix, :, :2]), axis=(2, 3)) <= 0.75) & (
            np.max(abs(o["change"][ix, :, :2]), axis=(2, 3)) <= 0.75
        )
        vals = levels[ix][valid][:, :2]
        print(lag, len(vals), np.median(vals, 0).round(3))
        rows.append(np.median(vals, 0))
    fig, axes = plt.subplots(1, 2, figsize=(11, 5))
    fig.subplots_adjust(top=0.72, bottom=0.22, left=0.075, right=0.97, wspace=0.22)
    fig.text(
        0.035,
        0.91,
        "The truck still weaves as steering delay grows",
        fontsize=19,
        color="#152b41",
        weight="bold",
    )
    fig.text(
        0.035,
        0.837,
        "Dec 20, 9:16–9:19 AM   /   62 mph   /   Estimated responses from a fitted model",
        fontsize=11,
        color="#47596b",
    )
    for ax, k, label in zip(
        axes, [3, 2], ["Lane position range (cm)", "Jitter (cm/s² RMS)"]
    ):
        for j, clr, offset, name in [
            (0, "#41628b", -0.18, "Comp off"),
            (1, "#c45928", 0.18, "In-Flight Comp"),
        ]:
            bars = ax.bar(
                np.arange(4) + offset,
                np.array(rows)[:, j, k],
                width=0.33,
                color=clr,
                label=name,
            )
            ax.bar_label(bars, fmt="%.1f" if k == 3 else "%.2f", fontsize=9, padding=3)
        ax.set_xticks(range(4), ["350 ms", "400 ms", "600 ms", "800 ms"])
        ax.axhline(
            ref[k], color="#163e37", lw=1.6, linestyle="--", label="Dec 7 recorded"
        )
        ax.set_ylim(0, np.max(np.array(rows)[:, :2, k]) * 1.22)
        ax.set_title(label, loc="left", fontsize=12, weight="bold")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(length=0, pad=5)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#e3e7ec", lw=0.6)
    fig.legend(
        *axes[0].get_legend_handles_labels(),
        ncol=3,
        frameon=False,
        loc="lower left",
        bbox_to_anchor=(0.035, 0.057)
    )
    fig.text(
        0.04,
        0.035,
        "Medians of valid pairs out of 120 per delay: 120, 120, 111 and 56. December 7 had two speed-matched windows.",
        fontsize=9,
        color="#47596b",
    )
    fig.savefig("Closed_Loop.png", dpi=160)
