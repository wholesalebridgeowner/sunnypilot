"""Generate a review diff and verify in a temporary offline checkout only."""
import difflib, tempfile, subprocess
from pathlib import Path
import numpy as np
import compare
src=Path('src/now_rampilot_bend_strength.py').read_text()
path='selfdrive/controls/lib/rampilot_bend_strength.py'
after=src.replace('EXTRA_MAX = 0.4         # m/s^2, a fifth of full torque at the fixed factor','EXTRA_MAX = 0.0         # Offline comparison: preserve bend tracking, suppress extra feed-forward.')
assert after!=src
patch=''.join(difflib.unified_diff(src.splitlines(True),after.splitlines(True),'a/'+path,'b/'+path))
Path('review-only.patch').write_text(patch)
base=np.load('outputs.npz')
with tempfile.TemporaryDirectory() as temp:
    dst=Path(temp)/path
    dst.parent.mkdir(parents=True)
    dst.write_text(src)
    def apply(*args):
        subprocess.run(['git','apply',*args,'-'],input=patch,text=True,check=True,cwd=temp)
    apply('--check')
    apply()
    assert dst.read_text()==after
    env={}
    exec(compile(dst.read_text(),'candidate','exec'),env)
    compare.BendStrength=env['BendStrength']
    for name in ['am','pm','bend']:
        z=compare.run(name)
        assert np.all(z[:,16]==0)
        assert np.array_equal(z[:,-1],base[name][:,-2])
        delta=350*(z[:,-1]-base[name][:,-1])
        print(name,'differing samples',np.count_nonzero(delta),'max absolute command delta',round(abs(delta).max(),4))
        if name!='bend':assert np.count_nonzero(delta)==0
    apply('--reverse')
    assert dst.read_text()==src
print('Patch and reversal verified against the recorded Git revision in a temporary directory.')
