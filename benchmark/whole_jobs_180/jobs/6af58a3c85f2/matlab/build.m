function mdl = build()
% BUILD  Creates the in-memory model "vibration_reject" and returns its name.
%   Root Inport  heads       fixdt(1,12,4), [3], Ts = 0.0078125 s
%   Root Outport localMotion fixdt(1,12,4), [3], Ts = 0.0078125 s
%   The MATLAB Function block holds the integer algorithm: stored words are
%   obtained as round(value*16), all arithmetic is exact integer arithmetic
%   in double, and the result is written back as word/16 so that the
%   fixdt(1,12,4) output carries the stored word unchanged.

Ts = 0.0078125;
mdl = 'vibration_reject';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
load_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts), 'StopTime', '10');

inBlk  = [mdl '/heads'];
outBlk = [mdl '/localMotion'];
fnBlk  = [mdl '/Residual'];

add_block('simulink/Sources/In1',  inBlk,  'Position', [30 60 60 74]);
add_block('simulink/Sinks/Out1',   outBlk, 'Position', [330 60 360 74]);
add_block('simulink/User-Defined Functions/MATLAB Function', fnBlk, ...
    'Position', [150 40 260 95]);

set_param(inBlk,  'OutDataTypeStr', 'fixdt(1,12,4)', 'PortDimensions', '3', ...
    'SampleTime', num2str(Ts));
set_param(outBlk, 'OutDataTypeStr', 'fixdt(1,12,4)', 'PortDimensions', '3');

% Port data types of the MATLAB Function block.
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fnBlk);

inData = Stateflow.Data(chart);
inData.Name = 'heads';
inData.Scope = 'Input';
inData.DataType = 'fixdt(1,12,4)';
inData.Props.Array.Size = '3';

outData = Stateflow.Data(chart);
outData.Name = 'localMotion';
outData.Scope = 'Output';
outData.DataType = 'fixdt(1,12,4)';
outData.Props.Array.Size = '3';

chart.Script = strjoin({
    'function localMotion = Residual(heads)'
    '% Stored-word algorithm: median removal, 3-tap smoothing, clip.'
    'persistent prevD'
    'if isempty(prevD)'
    '    prevD = zeros(3,1);'
    'end'
    'w = round(double(heads(:)) * 16);'
    'srt = sort(w);'
    'mid = srt(2);'
    'd = w - mid;'
    'x = 3*d + prevD;'
    'q = floor((x + 2) / 4);'
    'q = min(max(q, -700), 700);'
    'prevD = d;'
    'localMotion = fi(q / 16, 1, 12, 4);'
    'end'}, newline);

add_line(mdl, 'heads/1', 'Residual/1');
add_line(mdl, 'Residual/1', 'localMotion/1');

end
