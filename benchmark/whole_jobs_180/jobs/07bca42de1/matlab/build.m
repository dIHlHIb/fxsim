function mdlName = build()
% Roller vibration monitor: splits a Travel displacement into a smooth
% Slow part and a fast residual Fast. Built programmatically in memory.
%
% Ideal split (x = Travel, q = stored word, x = q/128):
%   Slow[k] = (x[k] + 2x[k-1] + x[k-2]) / 4
%   Fast[k] = x[k] - Slow[k]
% Output formats (16-bit budget: 9 + 7 = 16):
%   Slow : fixdt(1,9,5)  step 1/32  -> nearest rounding error <= 1/64
%   Fast : fixdt(1,7,3)  step 1/8   -> nearest rounding error <= 1/16
% Rounding is done on exact integer words (double holds these exactly).

T = 0.015625;
mdlName = 'roller_monitor';
if bdIsLoaded(mdlName)
    close_system(mdlName, 0);
end
new_system(mdlName);
set_param(mdlName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(T), 'SaveOutput', 'on', 'ReturnWorkspaceOutputs', 'on', ...
    'SaveFormat', 'Dataset');

% Root inport: Travel
inBlk = [mdlName '/Travel'];
add_block('simulink/Sources/In1', inBlk, 'Position', [30 60 60 74]);
set_param(inBlk, 'OutDataTypeStr', 'fixdt(1,11,7)', 'SampleTime', num2str(T), ...
    'PortDimensions', '1');

% Computation: MATLAB Function block with two persistent words (q[k-1], q[k-2])
fcnBlk = [mdlName '/Monitor'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnBlk, 'Position', [130 40 280 100]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnBlk);
chart.Script = [ ...
    'function [Slow, Fast] = Monitor(Travel)', newline, ...
    '%#codegen', newline, ...
    'persistent q1 q2', newline, ...
    'if isempty(q1)', newline, ...
    '    q1 = 0;', newline, ...
    '    q2 = 0;', newline, ...
    'end', newline, ...
    'q0 = double(Travel) * 128;          % exact stored word of Travel', newline, ...
    'N = q0 + 2*q1 + q2;                 % 512 * ideal Slow', newline, ...
    'SlowW = floor(N/16 + 0.5);          % Slow word, step 1/32, nearest', newline, ...
    'FastN = 3*q0 - 2*q1 - q2;           % 512 * ideal Fast (Fast = x - Slow)', newline, ...
    'FastW = floor(FastN/64 + 0.5);      % Fast word, step 1/8, nearest', newline, ...
    'Slow = fi(SlowW / 32, 1, 9, 5);', newline, ...
    'Fast = fi(FastW / 8, 1, 7, 3);', newline, ...
    'q2 = q1;', newline, ...
    'q1 = q0;', newline, ...
    'end', newline];
ins = chart.find('-isa', 'Stateflow.Data', 'Scope', 'Input');
for i = 1:numel(ins)
    ins(i).DataType = 'fixdt(1,11,7)';
end
outs = chart.find('-isa', 'Stateflow.Data', 'Scope', 'Output');
for i = 1:numel(outs)
    if strcmp(outs(i).Name, 'Slow')
        outs(i).DataType = 'fixdt(1,9,5)';
    else
        outs(i).DataType = 'fixdt(1,7,3)';
    end
end

% Root outports: Slow (port 1), Fast (port 2)
slowBlk = [mdlName '/Slow'];
add_block('simulink/Sinks/Out1', slowBlk, 'Position', [360 40 390 54]);
set_param(slowBlk, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,9,5)', ...
    'SampleTime', num2str(T), 'PortDimensions', '1');
fastBlk = [mdlName '/Fast'];
add_block('simulink/Sinks/Out1', fastBlk, 'Position', [360 100 390 114]);
set_param(fastBlk, 'Port', '2', 'OutDataTypeStr', 'fixdt(1,7,3)', ...
    'SampleTime', num2str(T), 'PortDimensions', '1');

add_line(mdlName, 'Travel/1', 'Monitor/1');
lSlow = add_line(mdlName, 'Monitor/1', 'Slow/1');
set_param(lSlow, 'Name', 'Slow');
lFast = add_line(mdlName, 'Monitor/2', 'Fast/1');
set_param(lFast, 'Name', 'Fast');
end
