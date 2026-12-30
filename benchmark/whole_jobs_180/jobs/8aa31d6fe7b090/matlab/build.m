function mdl = build()
% Corroborated acoustic arrival selector (combinational, no state).
% Pair code 1: A&B, 2: B&C, 3: A&C. Ties resolved in that priority.
% Forward the smaller time of the chosen pair if |diff| <= 0.75 us.

mdl = 'corroborated_arrival';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
Ts = '0.0009765625';
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', 'inf');
set_param(mdl, 'SaveOutput', 'off', 'ReturnWorkspaceOutputs', 'off');

inT  = 'fixdt(0,10,4)';
outA = 'fixdt(0,10,4)';
outP = 'fixdt(0,3,1)';

names = {'PickA', 'PickB', 'PickC'};
for i = 1:3
    blk = [mdl '/' names{i}];
    add_block('simulink/Sources/In1', blk, 'Position', [30, 40 + 60*(i-1), 60, 54 + 60*(i-1)]);
    set_param(blk, 'Port', num2str(i), 'OutDataTypeStr', inT, 'SampleTime', Ts, ...
        'SignalType', 'real');
end

fcnBlk = [mdl '/Select'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnBlk, ...
    'Position', [150, 40, 290, 180]);

rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnBlk);
ch.Script = sprintf([ ...
    'function [Arrival, Pair] = select_arrival(PickA, PickB, PickC) %%#codegen\n' ...
    'a = double(PickA);\n' ...
    'b = double(PickB);\n' ...
    'c = double(PickC);\n' ...
    'dAB = abs(a - b);\n' ...
    'dBC = abs(b - c);\n' ...
    'dAC = abs(a - c);\n' ...
    'if dAB <= dBC && dAB <= dAC\n' ...
    '    code = 1; lo = min(a, b); d = dAB;\n' ...
    'elseif dBC <= dAC\n' ...
    '    code = 2; lo = min(b, c); d = dBC;\n' ...
    'else\n' ...
    '    code = 3; lo = min(a, c); d = dAC;\n' ...
    'end\n' ...
    'if d <= 0.75\n' ...
    '    Arrival = lo;\n' ...
    '    Pair = code;\n' ...
    'else\n' ...
    '    Arrival = 0;\n' ...
    '    Pair = 0;\n' ...
    'end\n']);

% Scalar sizes for chart ports
ins = ch.find('-isa', 'Stateflow.Data', 'Scope', 'Input');
for i = 1:numel(ins)
    ins(i).Props.Array.Size = '1';
end
outs = ch.find('-isa', 'Stateflow.Data', 'Scope', 'Output');
for i = 1:numel(outs)
    outs(i).Props.Array.Size = '1';
end

% Outputs
outNames = {'Arrival', 'Pair'};
outTypes = {outA, outP};
for i = 1:2
    blk = [mdl '/' outNames{i}];
    cvt = [mdl '/Cvt' outNames{i}];
    add_block('simulink/Signal Attributes/Data Type Conversion', cvt, ...
        'Position', [320, 60 + 80*(i-1), 350, 74 + 80*(i-1)]);
    set_param(cvt, 'OutDataTypeStr', outTypes{i}, 'ConvertRealWorld', 'Real World Value', ...
        'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
    add_block('simulink/Sinks/Out1', blk, 'Position', [400, 60 + 80*(i-1), 430, 74 + 80*(i-1)]);
    set_param(blk, 'Port', num2str(i), 'OutDataTypeStr', outTypes{i}, 'SampleTime', Ts);
end

% Wiring
for i = 1:3
    add_line(mdl, [names{i} '/1'], sprintf('Select/%d', i), 'autorouting', 'on');
end
add_line(mdl, 'Select/1', 'CvtArrival/1', 'autorouting', 'on');
add_line(mdl, 'CvtArrival/1', 'Arrival/1', 'autorouting', 'on');
add_line(mdl, 'Select/2', 'CvtPair/1', 'autorouting', 'on');
add_line(mdl, 'CvtPair/1', 'Pair/1', 'autorouting', 'on');
end
