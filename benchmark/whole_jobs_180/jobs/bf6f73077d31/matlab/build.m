function mdl = build()
% Web tension regulator: whole-ampere current command, 0.125 s tick.
% Inputs  aim, readback : fixdt(1,12,4) stored words (value = word/16 N)
% Output  amps          : fixdt(1,9,2)  stored word = 4*q (q in A)
% Each tick: choose q in {-6..6} with |q - last| <= 2 minimising
% |readback + 0.5q - aim| (evaluated exactly as |r + 8q - a| in 1/16 N
% units), ties -> smaller |q|, then smaller q. last starts at 0 A.

mdl = 'web_tension_ctrl';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StopTime', '1000');

% Root inputs
ina = add_block('simulink/Sources/In1', [mdl '/aim'], 'Port', '1');
set_param(ina, 'OutDataTypeStr', 'fixdt(1,12,4)', 'SampleTime', '0.125', 'PortDimensions', '1');
inr = add_block('simulink/Sources/In1', [mdl '/readback'], 'Port', '2');
set_param(inr, 'OutDataTypeStr', 'fixdt(1,12,4)', 'SampleTime', '0.125', 'PortDimensions', '1');

% Controller (MATLAB Function block, persistent last issued current)
fb = add_block('simulink/User-Defined Functions/MATLAB Function', [mdl '/Ctrl']);

script = strjoin({
'function amps = ctrl(aim, readback)'
'% aim, readback: fixed-point inputs; work in 1/16 N stored-word units'
'persistent last'
'if isempty(last)'
'    last = 0;'
'end'
'a = round(double(aim) * 16);'
'r = round(double(readback) * 16);'
'lo = max(-6, last - 2);'
'hi = min(6, last + 2);'
'bestQ = 0;'
'bestE = Inf;'
'bestA = Inf;'
'for q = lo:hi'
'    e = abs(r + 8 * q - a);'
'    aq = abs(q);'
'    if e < bestE || (e == bestE && (aq < bestA || (aq == bestA && q < bestQ)))'
'        bestQ = q;'
'        bestE = e;'
'        bestA = aq;'
'    end'
'end'
'last = bestQ;'
'amps = bestQ;'
}, newline);

rt = sfroot();
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', [mdl '/Ctrl']);
ch.Script = script;

set_param(mdl, 'SimulationCommand', 'update');


% Output type conversion and root output
cv = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToAmps']);
set_param(cv, 'OutDataTypeStr', 'fixdt(1,9,2)', 'RndMeth', 'Floor', ...
    'DoSatur', 'off');
outp = add_block('simulink/Sinks/Out1', [mdl '/amps'], 'Port', '1');
set_param(outp, 'SampleTime', '0.125', 'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(1,9,2)');

set_param(mdl, 'SimulationCommand', 'update');
add_line(mdl, 'aim/1', 'Ctrl/1', 'autorouting', 'on');
add_line(mdl, 'readback/1', 'Ctrl/2', 'autorouting', 'on');
add_line(mdl, 'Ctrl/1', 'ToAmps/1', 'autorouting', 'on');
add_line(mdl, 'ToAmps/1', 'amps/1', 'autorouting', 'on');

end
