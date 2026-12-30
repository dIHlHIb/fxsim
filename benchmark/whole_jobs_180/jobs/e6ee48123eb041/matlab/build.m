function mdl = build()
%BUILD Reel transfer controller: hand/tension control with trim integrator.
%   Returns the name of the loaded model. Standard Simulink blocks only.
%   Internal arithmetic is double; every value involved is a multiple of
%   1/128 of magnitude below 2^10, so it is exact. Ports carry the specified
%   fixed-point types.

mdl = 'ReelTransfer';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625');
set_param(mdl, 'ReturnWorkspaceOutputs', 'on');

% ---- root inports (order and types from the interface table) ----
inT = {
  'SetForce', 'fixdt(1,12,5)', 1
  'Force',    'fixdt(1,12,5)', 2
  'Jog',      'fixdt(1,12,5)', 3
  'Hand',     'fixdt(0,3,1)',  4
  'Halt',     'fixdt(0,3,1)',  5 };
for k = 1:size(inT, 1)
    b = add_block('simulink/Sources/In1', [mdl '/' inT{k,1}], ...
        'Position', rect(0, k));
    set_param(b, 'Port', num2str(inT{k,3}), 'OutDataTypeStr', inT{k,2}, ...
        'SampleTime', '0.0625', 'PortDimensions', '1');
end

% ---- input conversion to double (exact for these values) ----
conv = {'SetForce', 'Force', 'Jog', 'Hand', 'Halt'};
for k = 1:numel(conv)
    addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', ['c' conv{k}], ...
        rect(1, k), 'OutDataTypeStr', 'double');
    L(mdl, [conv{k} '/1'], ['c' conv{k} '/1']);
end

% ---- main blocks: name, library, column, row, parameters ----
B = {};
B{end+1} = {'Err',        'simulink/Math Operations/Sum',              2, 1, 'Inputs', '+-'};
B{end+1} = {'pGain',      'simulink/Math Operations/Gain',             3, 1, 'Gain', '0.75'};
B{end+1} = {'e25',        'simulink/Math Operations/Gain',             3, 2, 'Gain', '0.25'};
B{end+1} = {'prevTrim',   'simulink/Discrete/Unit Delay',              3, 3, 'InitialCondition', '0', 'SampleTime', '0.0625'};
B{end+1} = {'propSum',    'simulink/Math Operations/Sum',              4, 2, 'Inputs', '++'};
B{end+1} = {'propSat',    'simulink/Discontinuities/Saturation',       5, 2, 'UpperLimit', '4', 'LowerLimit', '-4'};
B{end+1} = {'sumP',       'simulink/Math Operations/Sum',              6, 2, 'Inputs', '++'};
B{end+1} = {'eGt0',       'simulink/Logic and Bit Operations/Compare To Constant', 3, 5, 'relop', '>', 'const', '0'};
B{end+1} = {'eLt0',       'simulink/Logic and Bit Operations/Compare To Constant', 3, 6, 'relop', '<', 'const', '0'};
B{end+1} = {'sGt6',       'simulink/Logic and Bit Operations/Compare To Constant', 7, 2, 'relop', '>', 'const', '6'};
B{end+1} = {'sLtm6',      'simulink/Logic and Bit Operations/Compare To Constant', 7, 3, 'relop', '<', 'const', '-6'};
B{end+1} = {'rejHi',      'simulink/Logic and Bit Operations/Logical Operator', 8, 2, 'Operator', 'AND'};
B{end+1} = {'rejLo',      'simulink/Logic and Bit Operations/Logical Operator', 8, 3, 'Operator', 'AND'};
B{end+1} = {'rej',        'simulink/Logic and Bit Operations/Logical Operator', 9, 2, 'Operator', 'OR'};
B{end+1} = {'rejD',       'simulink/Signal Attributes/Data Type Conversion', 10, 2, 'OutDataTypeStr', 'double'};
B{end+1} = {'trimN',      'simulink/Signal Routing/Switch',            11, 2, 'Criteria', 'u2 ~= 0'};
B{end+1} = {'motorNsum',  'simulink/Math Operations/Sum',              11, 4, 'Inputs', '++'};
B{end+1} = {'motorN',     'simulink/Discontinuities/Saturation',       12, 4, 'UpperLimit', '6', 'LowerLimit', '-6'};
B{end+1} = {'jogSat',     'simulink/Discontinuities/Saturation',       3, 8, 'UpperLimit', '6', 'LowerLimit', '-6'};
B{end+1} = {'trimHsum',   'simulink/Math Operations/Sum',              4, 8, 'Inputs', '+-'};
B{end+1} = {'trimH',      'simulink/Discontinuities/Saturation',       5, 8, 'UpperLimit', '4', 'LowerLimit', '-4'};
B{end+1} = {'handC',      'simulink/Logic and Bit Operations/Compare To Constant', 2, 9, 'relop', '==', 'const', '1'};
B{end+1} = {'haltC',      'simulink/Logic and Bit Operations/Compare To Constant', 2, 10, 'relop', '==', 'const', '1'};
B{end+1} = {'handD',      'simulink/Signal Attributes/Data Type Conversion', 3, 9, 'OutDataTypeStr', 'double'};
B{end+1} = {'haltD',      'simulink/Signal Attributes/Data Type Conversion', 3, 10, 'OutDataTypeStr', 'double'};
B{end+1} = {'handSwT',    'simulink/Signal Routing/Switch',            6, 8, 'Criteria', 'u2 ~= 0'};
B{end+1} = {'handSwM',    'simulink/Signal Routing/Switch',            6, 9, 'Criteria', 'u2 ~= 0'};
B{end+1} = {'zero',       'simulink/Sources/Constant',                 6, 11, 'Value', '0'};
B{end+1} = {'haltSwT',    'simulink/Signal Routing/Switch',            8, 8, 'Criteria', 'u2 ~= 0'};
B{end+1} = {'haltSwM',    'simulink/Signal Routing/Switch',            8, 9, 'Criteria', 'u2 ~= 0'};
B{end+1} = {'trimOutD',   'simulink/Signal Attributes/Data Type Conversion', 10, 8, 'OutDataTypeStr', 'fixdt(1,14,7)', 'RndMeth', 'Nearest', 'DoSatur', 'on'};
B{end+1} = {'motorOutD',  'simulink/Signal Attributes/Data Type Conversion', 10, 9, 'OutDataTypeStr', 'fixdt(1,14,7)', 'RndMeth', 'Nearest', 'DoSatur', 'on'};
for k = 1:numel(B)
    r = B{k};
    addb(mdl, r{2}, r{1}, rect(r{3}, r{4}), r{5:end});
end

% ---- root outports (order and types from the interface table) ----
outT = {'Motor', 'motorOutD', 1; 'Trim', 'trimOutD', 2};
for k = 1:size(outT, 1)
    b = add_block('simulink/Sinks/Out1', [mdl '/' outT{k,1}], ...
        'Position', rect(13, k));
    set_param(b, 'Port', num2str(outT{k,3}), 'OutDataTypeStr', 'fixdt(1,14,7)', ...
        'SampleTime', '0.0625');
end

% ---- wiring ----
W = {
  'cSetForce/1', 'Err/1'
  'cForce/1',    'Err/2'
  'Err/1',       'pGain/1'
  'Err/1',       'e25/1'
  'prevTrim/1',  'propSum/1'
  'e25/1',       'propSum/2'
  'propSum/1',   'propSat/1'
  'pGain/1',     'sumP/1'
  'propSat/1',   'sumP/2'
  'Err/1',       'eGt0/1'
  'Err/1',       'eLt0/1'
  'sumP/1',      'sGt6/1'
  'sumP/1',      'sLtm6/1'
  'eGt0/1',      'rejHi/1'
  'sGt6/1',      'rejHi/2'
  'eLt0/1',      'rejLo/1'
  'sLtm6/1',     'rejLo/2'
  'rejHi/1',     'rej/1'
  'rejLo/1',     'rej/2'
  'rej/1',       'rejD/1'
  'prevTrim/1',  'trimN/1'
  'rejD/1',      'trimN/2'
  'propSat/1',   'trimN/3'
  'pGain/1',     'motorNsum/1'
  'trimN/1',     'motorNsum/2'
  'motorNsum/1', 'motorN/1'
  'cJog/1',      'jogSat/1'
  'jogSat/1',    'trimHsum/1'
  'pGain/1',     'trimHsum/2'
  'trimHsum/1',  'trimH/1'
  'cHand/1',     'handC/1'
  'cHalt/1',     'haltC/1'
  'handC/1',     'handD/1'
  'haltC/1',     'haltD/1'
  'trimH/1',     'handSwT/1'
  'handD/1',     'handSwT/2'
  'trimN/1',     'handSwT/3'
  'jogSat/1',    'handSwM/1'
  'handD/1',     'handSwM/2'
  'motorN/1',    'handSwM/3'
  'zero/1',      'haltSwT/1'
  'haltD/1',     'haltSwT/2'
  'handSwT/1',   'haltSwT/3'
  'zero/1',      'haltSwM/1'
  'haltD/1',     'haltSwM/2'
  'handSwM/1',   'haltSwM/3'
  'haltSwT/1',   'prevTrim/1'
  'haltSwT/1',   'trimOutD/1'
  'haltSwM/1',   'motorOutD/1'
  'trimOutD/1',  'Trim/1'
  'motorOutD/1', 'Motor/1'
};
for k = 1:size(W, 1)
    L(mdl, W{k,1}, W{k,2});
end

end

function r = rect(c, rw)
% grid placement: column c, row rw
x = 40 + 110 * c;
y = 40 + 55 * rw;
r = [x, y, x + 60, y + 30];
end

function addb(mdl, lib, name, pos, varargin)
b = add_block(lib, [mdl '/' name], 'Position', pos);
for i = 1:2:numel(varargin)
    set_param(b, varargin{i}, varargin{i+1});
end
end

function L(mdl, src, dst)
add_line(mdl, src, dst, 'autorouting', 'on');
end
