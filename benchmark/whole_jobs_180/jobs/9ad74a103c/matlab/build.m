function mdl = build()
%BUILD  Stage-light bank rotation (discrete, T = 0.0625 s, no extra latency).
%   Returns the name of the loaded Simulink model.
%
%   Logic per tick k:
%     take_b  = (take ~= 0)
%     trig    = take_b AND NOT previous take_b      (previous starts at 0)
%     active  = trig ? turn : previous active        (active starts at 0)
%     lamps   = blackout ? [0 0 0] : permutation(active) of levels
%   Permutation: 0 -> [a b c], 1 -> [b c a], 2 -> [c a b].

mdl = 'stage_light_rotation';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StartTime', '0', 'StopTime', 'inf');

T = '0.0625';
LV = 'fixdt(0,9,5)';

% ---- root inports (order fixed by task) ----
add_port(mdl, 'Inport', 'levels',   [40 40 140 60],  'OutDataTypeStr', LV, 'PortDimensions', '3', 'SampleTime', T, 'Port', '1');
add_port(mdl, 'Inport', 'turn',     [40 150 140 170], 'OutDataTypeStr', 'fixdt(0,4,1)', 'SampleTime', T, 'Port', '2');
add_port(mdl, 'Inport', 'take',     [40 260 140 280], 'OutDataTypeStr', 'fixdt(0,2,1)', 'SampleTime', T, 'Port', '3');
add_port(mdl, 'Inport', 'blackout', [40 370 140 390], 'OutDataTypeStr', 'fixdt(0,2,1)', 'SampleTime', T, 'Port', '4');

% ---- lane split ----
add_b(mdl, 'simulink/Signal Routing/Demux', 'split', [180 30 190 130], 'Outputs', '3');

% ---- take edge detection ----
add_b(mdl, 'simulink/Logic and Bit Operations/Compare To Constant', 'takeIsOne', [180 250 260 280], ...
    'relop', '~=', 'const', '0');
add_b(mdl, 'simulink/Discrete/Unit Delay', 'prevTake', [300 330 330 350], ...
    'InitialCondition', '0', 'SampleTime', '-1');
add_b(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'notPrevTake', [360 330 390 350], ...
    'Operator', 'NOT');
add_b(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'trigger', [300 240 340 280], ...
    'Operator', 'AND', 'Inputs', '2');

% ---- active turn register ----
add_b(mdl, 'simulink/Signal Routing/Switch', 'activeSel', [420 150 460 200], ...
    'Criteria', 'u2 ~= 0', 'OutDataTypeStr', 'fixdt(0,4,1)');
add_b(mdl, 'simulink/Discrete/Unit Delay', 'activeMem', [420 220 450 250], ...
    'InitialCondition', '0', 'SampleTime', '-1');

% ---- permutation index (zero-based 0,1,2) ----
add_b(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'idxConv', [500 150 560 180], ...
    'OutDataTypeStr', 'uint8', 'ConvertRealWorld', 'Real World Value (RWV)');

% ---- three permuted lanes ----
mpNames = {'permA', 'permB', 'permC'};
for i = 1:3
    add_b(mdl, 'simulink/Signal Routing/Multiport Switch', mpNames{i}, [600 40+120*(i-1) 640 100+120*(i-1)], ...
        'Inputs', '3', 'DataPortOrder', 'Zero-based contiguous');
end

% ---- blackout gating ----
add_b(mdl, 'simulink/Logic and Bit Operations/Compare To Constant', 'boIsOne', [180 380 260 400], ...
    'relop', '~=', 'const', '0');
add_b(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'show', [300 380 340 400], ...
    'Operator', 'NOT');
gateNames = {'gateA', 'gateB', 'gateC'};
for i = 1:3
    add_b(mdl, 'simulink/Signal Routing/Switch', gateNames{i}, [700 40+120*(i-1) 740 80+120*(i-1)], ...
        'Criteria', 'u2 ~= 0', 'OutDataTypeStr', LV);
    add_b(mdl, 'simulink/Sources/Constant', ['zero' gateNames{i}(end)], [700 90+120*(i-1) 730 110+120*(i-1)], ...
        'Value', '0', 'OutDataTypeStr', LV, 'SampleTime', '-1');
end

% ---- output mux and root outports ----
add_b(mdl, 'simulink/Signal Routing/Mux', 'lampMux', [780 60 790 340], 'Inputs', '3');
add_port(mdl, 'Outport', 'lamps',  [860 150 890 170], 'OutDataTypeStr', LV, 'SampleTime', T, 'Port', '1');
add_port(mdl, 'Outport', 'active', [860 280 890 300], 'OutDataTypeStr', 'fixdt(0,4,1)', 'SampleTime', T, 'Port', '2');

% ================= wiring =================
L = @(s, d) add_line(mdl, s, d, 'autorouting', 'on');

% levels -> lanes
L('levels/1', 'split/1');

% take edge
L('take/1', 'takeIsOne/1');
L('takeIsOne/1', 'prevTake/1');
L('takeIsOne/1', 'trigger/1');
L('prevTake/1', 'notPrevTake/1');
L('notPrevTake/1', 'trigger/2');

% active register: port1 = turn, port2 = trigger, port3 = memory
L('turn/1', 'activeSel/1');
L('trigger/1', 'activeSel/2');
L('activeMem/1', 'activeSel/3');
L('activeSel/1', 'activeMem/1');
L('activeSel/1', 'idxConv/1');
L('activeSel/1', 'active/1');

% permutation lanes: port1 = index, ports 2..4 = data
L('idxConv/1', 'permA/1');
L('idxConv/1', 'permB/1');
L('idxConv/1', 'permC/1');
% A = split/1, B = split/2, C = split/3
L('split/1', 'permA/2');  L('split/2', 'permA/3');  L('split/3', 'permA/4');   % [a b c]
L('split/2', 'permB/2');  L('split/3', 'permB/3');  L('split/1', 'permB/4');   % [b c a]
L('split/3', 'permC/2');  L('split/1', 'permC/3');  L('split/2', 'permC/4');   % [c a b]

% blackout
L('blackout/1', 'boIsOne/1');
L('boIsOne/1', 'show/1');
L('permA/1', 'gateA/1');  L('show/1', 'gateA/2');  L('zeroA/1', 'gateA/3');
L('permB/1', 'gateB/1');  L('show/1', 'gateB/2');  L('zeroB/1', 'gateB/3');
L('permC/1', 'gateC/1');  L('show/1', 'gateC/2');  L('zeroC/1', 'gateC/3');

% output
L('gateA/1', 'lampMux/1');
L('gateB/1', 'lampMux/2');
L('gateC/1', 'lampMux/3');
L('lampMux/1', 'lamps/1');
end

% ---------- helpers ----------
function b = add_b(mdl, lib, name, pos, varargin)
b = [mdl '/' name];
add_block(lib, b, 'MakeNameUnique', 'off', 'Position', pos);
for k = 1:2:numel(varargin)
    set_param(b, varargin{k}, varargin{k+1});
end
end

function b = add_port(mdl, kind, name, pos, varargin)
if strcmp(kind, 'Inport')
    lib = 'simulink/Sources/In1';
else
    lib = 'simulink/Sinks/Out1';
end
b = add_b(mdl, lib, name, pos, varargin{:});
end
