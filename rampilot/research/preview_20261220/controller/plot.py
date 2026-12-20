from preview import *
from matplotlib import pyplot as plt
fig,axs=plt.subplots(2,1,figsize=(11,6.4),sharex=True)
fig.subplots_adjust(top=.79,bottom=.14,left=.095,right=.967,hspace=.45)
fig.text(.05,.925,'A 10-second preview found all three bends',color='#14293f',size=20,weight='bold')
fig.text(.05,.864,'December 20   /   3:37–3:39 PM Central   /   The second right was sharper than the GPS estimate.',size=11,color='#475b71')
ax=axs[0]
ax.plot(tt,actual,color='#113a68',label='Recorded speed × yaw rate',lw=1.45)
ax.plot(t+10,forecast(10),color='#d56622',label='GPS forecast issued 10 s earlier',lw=2,ls='--')
ax.set_ylabel('Lateral motion (m/s²)')
ax=axs[1]
ax.plot(tt,r[:,13],color='#007665',lw=2,label='Estimated position relative to lane center')
ax.set_ylabel('Lane offset (cm)')
ax.set_ylim(-61,61)
for ax in axs:
 ax.set_xlim(0,130)
 ax.axhline(0,color='#8a9cae',lw=.75)
 for lo,hi in [(6,21),(35,45),(88,115)]:ax.axvspan(lo,hi,color='#e7eef5',zorder=-2)
 ax.spines[['top','right','left']].set_visible(False)
 ax.legend(frameon=False,ncol=2,loc='lower left',bbox_to_anchor=(0,1),fontsize=10)
 ax.grid(axis='y',color='#cedce6',alpha=.45)
axs[1].set_xticks(range(0,131,15),[f'3:{37+i//60:02d}:{i%60:02d}' for i in range(0,131,15)])
fig.text(.05,.035,'Left is positive. Shading marks each bend. The forecast used December 19 GPS from the opposite carriageway.',size=10,color='#405164')
fig.savefig('Ram_Preview.png',dpi=170)
