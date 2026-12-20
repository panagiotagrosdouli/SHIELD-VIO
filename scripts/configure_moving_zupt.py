"""Create a fresh-epoch-only ZUPT ablation without changing the prior config."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def configure(source,profile):
    if profile not in ('original','strict_disparity','bootstrap_only'): raise ValueError('unknown ZUPT profile')
    text=source.read_text(); target=source.with_name('fresh_estimator_config.yaml')
    if target.exists(): raise FileExistsError(target)
    pattern=r'(?m)^zupt_max_disparity:\s*0\.5(?=\s|$)'
    if len(re.findall(pattern,text))!=1 or not re.search(r'(?m)^try_zupt:\s*true\b',text) or not re.search(r'(?m)^zupt_chi2_multipler:\s*0\b',text):
        raise ValueError('unexpected baseline ZUPT configuration')
    new=re.sub(pattern,'zupt_max_disparity: 0.02',text) if profile=='strict_disparity' else text
    target.write_text(new)
    receipt={'profile':profile,'prior_config_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'fresh_config_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'prior_disparity_px':.5,'fresh_disparity_px':.02 if profile=='strict_disparity' else .5,'bootstrap_only':profile=='bootstrap_only','try_zupt_unchanged':True,'confirmatory':False}
    target.with_name('fresh_zupt_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--config',type=Path,required=True); p.add_argument('--profile',choices=('original','strict_disparity','bootstrap_only'),required=True); a=p.parse_args(); print(json.dumps(configure(a.config,a.profile)))
