import numpy as np
import matplotlib.pyplot as plt
d=np.load('bends.npz')
t=d['t']
fig,axes=plt.subplots(2,1,figsize=(11,6))
fig.subplots_adjust(left=.1,right=.965,top=.79,bottom=.13,hspace=.46)
fig.text(.045,.92,'The Ram swung across center after each bend',fontsize=19,weight='bold',color='#172f48')
fig.text(.045,.855,'December 20   /   GPS-confirmed turns   /   Camera-estimated lane position   /   Central time',fontsize=11,color='#49596b')
for ax,(lo,hi,turns) in zip(axes,[(0,55,[(6,21),(35,45)]),(80,135,[(88,115)])]):
    for a,b in turns:
        ax.axvspan(a,b,color='#ffeed6')
        q=(t>=a)&(t<b)
        print(a,b,'GPS turn',np.ptp(d['relativeBearing'][q]),'peak output',max(abs(d['output'][q])),'speed',d['speed'][q].mean())
    ax.axhline(0,c='#8697a8',lw=1)
    q=(t>=lo)&(t<hi)
    assert d['active'][q].min() and not d['pressed'][q].max() and not d['saturated'][q].max()
    ax.plot(t[q],d['lane'][q],color='#006875',lw=2)
    for a,b in turns:
        for j,k in [(a,b),(b,min(b+13,hi))]:
            ind=np.where((t>=j)&(t<k))[0]
            sign=(1 if a==88 else -1)*(1 if j==a else -1)
            i=ind[np.argmax(sign*d['lane'][ind])]
            ax.scatter(t[i],d['lane'][i],color='#af451a',zorder=5)
            ax.text(t[i],d['lane'][i]+sign*9,f"{d['lane'][i]:+.0f} cm",ha='center',va='center',fontsize=10)
    ax.set(xlim=(lo,hi),ylim=(-68,68),yticks=[-50,0,50],yticklabels=['50 right','Center','50 left'])
    ax.set_xticks(range(lo,hi+1,5),[f"3:{37+i//60:02d}:{i%60:02d}" for i in range(lo,hi+1,5)],fontsize=9)
    ax.spines[['top','right','left']].set_visible(False)
    ax.set_title('Two right bends' if lo==0 else 'Left bend',loc='left',weight='bold',fontsize=12)
fig.text(.1,.025,'Shading shows the approximate turn intervals. Distances are relative to detected lane center.',fontsize=10,color='#485b69')
fig.savefig('Ram_Bends.png',dpi=160)
