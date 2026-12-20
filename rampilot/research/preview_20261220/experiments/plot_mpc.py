from physics import record
from mpc_twin import simulate,grid
import matplotlib.pyplot as plt
import numpy as np
x=record['today']
j=np.searchsorted(x[:,0],960)
w=x[j-95:j+1800][None]
r=simulate(w,grid())
a=simulate(w,grid(),additive=True)
fig,axs=plt.subplots(2,1,figsize=(11,5.7))
fig.subplots_adjust(top=.73,left=.09,right=.965,bottom=.13,hspace=.46)
fig.text(.04,.92,'The predicted lane swings persisted',fontsize=20,weight='bold',color='#14293f')
fig.text(.04,.855,'Ram 1500    /    December 20, 9:16–9:19 AM    /    24-model median at 700 ms effective lag',fontsize=11,color='#475b71')
for ax,span in zip(axs,[(0,180),(15,55)]):
    t=np.arange(1800)/10
    for series,label,color,style in [(a['lane'][:,0,1],'Added steering','#be613c','-'),(r['lane'][:,0,0],'Recorded','#163962','-'),(r['lane'][:,0,1],'Ease-off only','#00877b','--')]:
        ax.plot(t,np.median(series,0),style,color=color,label=label,lw=1.8)
    ax.set_xlim(*span)
    ax.set_ylabel('Lane offset (cm)')
    ax.grid(axis='y',color='#dce5ed')
    ax.spines[['top','right','left']].set_visible(False)
axs[0].legend(ncol=3,frameon=False,loc='lower left',bbox_to_anchor=(0,1.01))
axs[1].set_title('Detail from the same replay',loc='left',fontsize=11)
axs[1].set_xlabel('Seconds after 9:16 AM')
fig.savefig('Ram_MPC.png',dpi=165)
