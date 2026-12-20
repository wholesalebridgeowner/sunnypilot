from score import *
for start in (10,50,90):
 for group in (False,True):
  w=[r for r in extract(start) if (r[0]>=25)==group]
  print('holdout' if group else 'development','offset',start/10,'windows',w)
  score(w,0,.12,start==10 and group)
