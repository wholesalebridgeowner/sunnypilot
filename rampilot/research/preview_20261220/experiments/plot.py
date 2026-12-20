import matplotlib.pyplot as plt
from timing20 import signals

fig, axs = plt.subplots(4, 2, figsize=(12, 7), sharex=True, sharey="row")
fig.subplots_adjust(
    top=0.82, left=0.17, right=0.98, bottom=0.14, hspace=0.27, wspace=0.1
)
fig.text(
    0.035,
    0.935,
    "How a steering correction travels through the truck",
    fontsize=19,
    weight="bold",
    color="#18354a",
)
fig.text(
    0.035,
    0.89,
    "Recorded signals near 62 mph  •  Each column covers 26 seconds  •  Positive values point left",
    fontsize=11,
    color="#425c6b",
)
for col, (key, start, title) in enumerate(
    [("ref", 47998, "Dec 7    10:19:58 PM"), ("today", 978, "Dec 20    9:16:18 AM")]
):
    t, v, c, g, z, d = signals(key, start, start + 26)
    for i, (j, label, color) in enumerate(
        [
            (3, "Lane offset\ncm", "#15645b"),
            (0, "Model request\nm/s²", "#b45c1f"),
            (2, "Sent torque\nnormalized", "#704fa1"),
            (4, "Yaw rate\n°/s", "#18558d"),
        ]
    ):
        ax = axs[i, col]
        ax.axhline(0, color="#acb8be", lw=0.8)
        ax.plot(t - start, z[j], lw=1.7, color=color)
        ax.grid(axis="x", color="#d5dfe3", lw=0.5)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.tick_params(length=0, labelsize=9, pad=4)
        ax.set_xlim(0, 26)
        if not col:
            ax.set_ylabel(
                label,
                rotation=0,
                ha="right",
                va="center",
                labelpad=17,
                color=color,
                weight="bold",
            )
        if i == 0:
            ax.set_title(title, loc="left", fontsize=12, weight="bold", pad=10)
        if i == 3:
            ax.set_xlabel("Elapsed seconds", labelpad=6)
fig.text(
    0.035,
    0.025,
    "Lane offset uses the midpoint of the two detected lines. Curves connect reduced log samples. Torque is the command sent to the steering system.",
    fontsize=9,
    color="#425c6b",
)
fig.savefig("Steering_Timing.png", dpi=155)
