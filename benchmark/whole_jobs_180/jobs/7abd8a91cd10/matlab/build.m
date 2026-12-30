function modelName = build()
%BUILD Create the split-range pressure station model in memory and return its name.
%   Root Inports : demand, sensor, hand, lever   (in port order)
%   Root Outports: drive, bias                   (in port order)
%   All arithmetic is exact: values are kept as integers in units of 1/32
%   (the LSB of fixdt(1,14,5)); the MATLAB Function block holds the bias state.

modelName = 'pressure_station';
if bdIsLoaded(modelName)
    close_system(modelName, 0);
end
new_system(modelName);
set_param(modelName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.03125', 'StopTime', '1');

fx = 'fixdt(1,14,5)';
inNames = {'demand', 'sensor', 'hand', 'lever'};
inTypes = {fx, fx, 'fixdt(0,3,1)', fx};
for i = 1:numel(inNames)
    p = [modelName '/' inNames{i}];
    add_block('simulink/Sources/In1', p, 'Position', [30, 40 + 60*(i-1), 60, 54 + 60*(i-1)]);
    set_param(p, 'Port', num2str(i), 'OutDataTypeStr', inTypes{i}, ...
        'SampleTime', '0.03125', 'PortDimensions', '1');
end

ctrl = [modelName '/Ctrl'];
add_block('simulink/User-Defined Functions/MATLAB Function', ctrl, 'Position', [160, 60, 290, 220]);

outNames = {'drive', 'bias'};
for i = 1:numel(outNames)
    p = [modelName '/' outNames{i}];
    add_block('simulink/Sinks/Out1', p, 'Position', [370, 80 + 90*(i-1), 400, 94 + 90*(i-1)]);
    set_param(p, 'Port', num2str(i), 'OutDataTypeStr', fx, ...
        'SampleTime', '0.03125', 'PortDimensions', '1');
end

% Control law (Stateflow MATLAB function).
lines = {
 'function [drive, bias] = ctrl_law(demand, sensor, hand, lever)'
 '% Units: 1 stored unit = 1/32 of the listed unit (V or kPa).'
 'persistent bstore'
 'if isempty(bstore)'
 '    bstore = 0;'
 'end'
 'kerr = double(demand)*32 - double(sensor)*32;   % error, 1/32 kPa units'
 'P = 2*kerr;                                      % 2 V/kPa, 1/32 V units'
 'lev = double(lever)*32;                          % lever, 1/32 V units'
 'if double(hand) ~= 0'
 '    newb = min(max(lev - P, -192), 192);         % manual: bias tracks lever'
 '    drv = lev;'
 'else'
 '    inc = fix(kerr/4);                           % 0.25 V/kPa, truncated to 1/32 V'
 '    cand = min(max(bstore + inc, -192), 192);    % clipped to [-6, 6] V'
 '    ptot = P + cand;'
 '    rej = (inc > 0 && ptot > 320) || (inc < 0 && ptot < -320);'
 '    if rej'
 '        newb = bstore;'
 '    else'
 '        newb = cand;'
 '    end'
 '    drv = min(max(P + newb, -320), 320);         % command clipped to [-10, 10] V'
 'end'
 'bstore = newb;'
 'drive = fi(drv/32, 1, 14, 5);'
 'bias = fi(newb/32, 1, 14, 5);'
 };
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', ctrl);
chart.Script = strjoin(lines, newline);

argTypes = struct('demand', fx, 'sensor', fx, 'hand', 'fixdt(0,3,1)', 'lever', fx, ...
    'drive', fx, 'bias', fx);
dataObjs = chart.find('-isa', 'Stateflow.Data');
for k = 1:numel(dataObjs)
    d = dataObjs(k);
    if ismember(d.Scope, {'Input', 'Output'}) && isfield(argTypes, d.Name)
        d.DataType = argTypes.(d.Name);
    end
end

for i = 1:numel(inNames)
    add_line(modelName, [inNames{i} '/1'], sprintf('Ctrl/%d', i), 'autorouting', 'on');
end
for i = 1:numel(outNames)
    add_line(modelName, sprintf('Ctrl/%d', i), [outNames{i} '/1'], 'autorouting', 'on');
end
end
