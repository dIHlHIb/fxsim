"""Public graph and export behavior locks. --tree points at another product tree to check (default: this one)."""
from pathlib import Path
import argparse
import copy
import hashlib
import json
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / 'requests.json').read_text())
parser = argparse.ArgumentParser()
parser.add_argument('--tree', type=Path, default=HERE.parents[1])
TREE = parser.parse_args().tree.resolve()

def call(q, mode='python', entry='fxgraph'):
    wire = dict(q, engine=mode) if entry=='fxgraph' else q
    run = subprocess.run([sys.executable,'-B',TREE/'engine'/entry], cwd=TREE, input=json.dumps(wire)+'\n',
                         capture_output=True, text=True, timeout=30,
                         env=dict(os.environ,FXGRAPH_RUNLOG=os.devnull,FXGRAPH_ERRLOG=os.devnull))
    return json.loads(run.stdout)

def fixed_ic():
    q = copy.deepcopy(CASES['reset_min'])
    for x in ('1e6','0.1','0'):
        q['design']['blocks']['B']['InitialCondition'] = x
        for mode in ('python','c'):
            r = call(q,mode)
            assert r['outputs']['y']['ints']==[100] and 'design.blocks.B.InitialCondition' not in r['parameter_quantization']
    b=q['design']['blocks']['B']
    b.update(InitialConditionSource='internal',InitialCondition='1e6')
    del q['design']['blocks']['i'],q['inputs']['i']
    q['design']['lines']=[l for l in q['design']['lines'] if l['src']!='i']
    for mode in ('python','c'):
        r=call(q,mode)
        assert r['code']=='PORT_TYPE_INVALID' and r['where']=='design.blocks.B.InitialCondition'

def graph_width():
    q=copy.deepcopy(CASES['falling'])
    # ASIC/FPGA, explicit unsigned intermediate fixdt(0,32,31), saturation on, a falling step outside it: answered
    # with Floor and UseLastTableValue on; one setting away (Nearest) the cell is not supported, so every engine
    # refuses it with the same reason (not a C-core capability gap)
    assert len(next(iter(q['inputs'].values()))['ints'])==1
    for mode,engines in (('python',('python',)),('auto',('python','c','c-lowered')),('c',('c','c-lowered'))):
        wire=json.dumps(dict(q,engine=mode))+'\n'
        run=subprocess.run([sys.executable,'-B',TREE/'engine'/'fxgraph'],cwd=TREE,input=wire,capture_output=True,text=True,
                           timeout=30,env=dict(os.environ,FXGRAPH_RUNLOG=os.devnull,FXGRAPH_ERRLOG=os.devnull))
        assert run.returncode==0 and len(run.stdout.splitlines())==1, (mode, run.returncode)
        r=json.loads(run.stdout)
        # one port of type sfix16_En0, one stored integer (a real int, not a boolean or float), on the requested
        # route, bound to this request
        assert r['status']=='ok' and r['metrics']['engine'] in engines and r['metrics']['nsteps']==1 and \
            r['input_sha256']==hashlib.sha256(wire.rstrip('\n').encode()).hexdigest() and \
            list(r['outputs'])==['y'] and {k:v for k,v in r['outputs']['y'].items() if k!='ints'}=={'type':'fixdt(1,16,0)','s':1,'wl':16,'fl':0} and \
            len(r['outputs']['y']['ints'])==1 and \
            type(r['outputs']['y']['ints'][0]) is int, (mode, r)
    q['design']['blocks']['B']['RndMeth']='Nearest'
    for mode in ('python','auto','c'):
        r=call(q,mode)
        assert r['status']=='error' and r['code']=='UNSUPPORTED' and 'explicit unsigned intermediate' in r['message'], (mode, r)
    q['design']['blocks']['B']['Table']='[55.0 56.0 57.0]'
    # rising steps inside the intermediate type: answered, C gives Python's words
    r=call(q,'c')
    assert r['status']=='ok' and r['metrics']['engine'] in ('c','c-lowered') and r['outputs']==call(q,'python')['outputs'], r
    assert call(q,'auto')['outputs']==call(q,'python')['outputs']
    r=call(CASES['dti'],'c')
    assert r['code']=='UNSUPPORTED_WIDTH' and 'auto' in r['next_step'] and 'wider' not in r['next_step']

def float_defaults():
    q=copy.deepcopy(CASES['dti'])
    r=call(q)
    expected={'IntegratorMethod':'Integration: Forward Euler','gainval':'1.0','InitialCondition':'0','LimitOutput':'off'}
    assert all(r['assumed_defaults']['S'][k]==v for k,v in expected.items())
    assert 'S' in r['summary']['blocks_with_assumed_defaults']
    assert r['assumed_defaults']['y']['OutDataTypeStr']=='Inherit: auto'
    q['design']['blocks']['S'].update(expected)
    s=call(q)
    assert s['outputs']==r['outputs'] and not (set(s.get('assumed_defaults',{}).get('S',{})) & set(expected))

def float_multirate():
    r=call(CASES['multi_ports'])
    assert r['parameter_quantization']=={} and r['summary']['parameters_quantized']==0
    assert r['assumed_defaults']=={name:{'OutDataTypeStr':'Inherit: auto'} for name in ('y','z')}
    assert r['outputs']['y']['t']==['0','1','2'] and r['outputs']['z']['t']==['0','2']

def float_multirate_quantization():
    r=call(CASES['multi_lookup'])
    assert r['outputs']['y']['ints']==[0,26,128]
    assert r['summary']['parameters_quantized']==1
    assert r['parameter_quantization']=={'design.blocks.B.Table[2]': {
        'written':'0.1','type':'fixdt(1,16,8)','used':'0.1015625',"why":"rounded to the type's precision"}}

def vector_selector():
    q=CASES['float_col_root'];r=call(q)
    assert r['where']=='outputs' and 'unavailable as an output key' in r['message'] and 'y[2]' in r['message']
    assert call(dict(q,outputs=['y[2]']))['outputs']['y[2]']['vals']==[3]
    assert set(call(dict(q,outputs='outports'))['outputs'])=={'y[1]','y[2]'}

def period_reason():
    q=copy.deepcopy(CASES['equal_period'])
    alias=call(q)
    q['design']['blocks']['u1']['SampleTime']=q['design']['blocks']['S']['SampleTime']
    assert alias['outputs']==call(q)['outputs']
    q['design']['blocks']['u1']['SampleTime']='1'
    assert call(q)['status']=='error'

def typed_options():
    q=CASES['dti']
    for opt in ('diagnostics','cost'):
        for value in (1,'true'):
            r=call(dict(q,**{opt:value}))
            assert r['code']=='BAD_PARAM' and r['where']==opt
        assert call(dict(q,**{opt:True}))['code']=='UNSUPPORTED'
        assert call(dict(q,**{opt:False}))['status']=='ok'

def ragged():
    for key in ('text_2','ragged_float'):
        for mode in ('python','c'):
            q=copy.deepcopy(CASES[key]);r=call(q,mode)
            assert r['code']=='BAD_PARAM' and r['message']=='rows of different lengths'
            q['design']['blocks']['B']['Table']='[1 2;3 4]'
            assert call(q,mode)['message']=='a 1-D table must be a vector'
            q['design']['blocks']['B']['Table']='[1 2 3]'
            assert call(q)['status']=='ok'

def accumulator_span():
    q=CASES['acc_min'];r=call(q)
    assert r['code']=='UNSUPPORTED' and 'below the word length' in r['message']
    q=copy.deepcopy(q);q['design']['blocks']['y']['OutDataTypeStr']='fixdt(1,7,6)'
    assert call(q)['status']=='ok'

def export_reason():
    r=call(CASES['on_grid_computed'],entry='fxexport')
    assert r['code']=='UNSUPPORTED_EXPORT' and 'directly from a root Inport' in r['message'] and 'off-grid' not in r['message']

failures=[]
for test in (fixed_ic,graph_width,float_defaults,float_multirate,float_multirate_quantization,vector_selector,period_reason,typed_options,ragged,accumulator_span,export_reason):
    try: test()
    except (KeyError,AssertionError) as error:
        failures.append(test.__name__)
        print('FAIL',test.__name__,repr(error),flush=True)
    else: print('PASS',test.__name__,flush=True)
raise SystemExit(bool(failures))
