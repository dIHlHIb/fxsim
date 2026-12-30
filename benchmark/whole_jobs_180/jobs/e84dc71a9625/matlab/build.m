function mdl = build()
% Builds the spacer counter model and returns its name (model left loaded).
%   Inport  beam   fixdt(1,11,4)  0.125 s
%   Outport pocket fixdt(0,3,0)   0.125 s
%   Outport seal   fixdt(0,2,0)   0.125 s
%
% Logic (per tick t, beam sample x):
%   ge   = (x >= 2.5)
%   q    = ge AND NOT(ge[t-1]) AND NOT(ge[t-2])      (both pre-start samples are 0 V)
%   s    = pocket[t-1]                                (open-sleeve count, 0..6)
%   pocket[t] = q ? ((s == 6) ? 0 : s+1) : s
%   seal[t]   = q AND (s == 6)

mdl = 'spacer_counter';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StopTime', '10');

P = [mdl '/'];
LOG = 'simulink/Logic and Bit Operations/';
DSC = 'simulink/Discrete/';
SRT = 'simulink/Signal Routing/';
SRC = 'simulink/Sources/';
SNK = 'simulink/Sinks/';
MTH = 'simulink/Math Operations/';
SAT = 'simulink/Signal Attributes/';

% Root ports
add_block([SRC 'In1'], [P 'beam'], 'Position', [30 60 60 74]);
set_param([P 'beam'], 'OutDataTypeStr', 'fixdt(1,11,4)', 'SampleTime', '0.125');
add_block([SNK 'Out1'], [P 'pocket'], 'Position', [1000 60 1030 74]);
set_param([P 'pocket'], 'OutDataTypeStr', 'fixdt(0,3,0)', 'SampleTime', '0.125');
add_block([SNK 'Out1'], [P 'seal'], 'Position', [1000 300 1030 314]);
set_param([P 'seal'], 'OutDataTypeStr', 'fixdt(0,2,0)', 'SampleTime', '0.125');

% Constants
add_block([SRC 'Constant'], [P 'c25'], 'Position', [100 20 130 40]);
set_param([P 'c25'], 'Value', '2.5', 'OutDataTypeStr', 'fixdt(1,11,4)');
add_block([SRC 'Constant'], [P 'c6'], 'Position', [100 400 130 420]);
set_param([P 'c6'], 'Value', '6', 'OutDataTypeStr', 'fixdt(0,3,0)');
add_block([SRC 'Constant'], [P 'one'], 'Position', [100 430 130 450]);
set_param([P 'one'], 'Value', '1', 'OutDataTypeStr', 'fixdt(0,3,0)');
add_block([SRC 'Constant'], [P 'zero'], 'Position', [100 460 130 480]);
set_param([P 'zero'], 'Value', '0', 'OutDataTypeStr', 'fixdt(0,3,0)');

% Qualification: ge >= 2.5 with two previous samples strictly below
add_block([LOG 'Relational Operator'], [P 'ge'], 'Position', [160 55 200 85]);
set_param([P 'ge'], 'Operator', '>=');
add_block([DSC 'Unit Delay'], [P 'd1'], 'Position', [240 100 270 130]);
local_delay(P, 'd1', 'boolean');
add_block([DSC 'Unit Delay'], [P 'd2'], 'Position', [300 100 330 130]);
local_delay(P, 'd2', 'boolean');
add_block([LOG 'Logical Operator'], [P 'nd'], 'Position', [360 110 400 140]);
set_param([P 'nd'], 'Operator', 'NOR', 'Inputs', '2');
add_block([LOG 'Logical Operator'], [P 'q'], 'Position', [440 60 480 100]);
set_param([P 'q'], 'Operator', 'AND', 'Inputs', '2');

% Open-sleeve count state and next-state logic
add_block([DSC 'Unit Delay'], [P 'pd'], 'Position', [700 380 730 410]);
local_delay(P, 'pd', 'fixdt(0,3,0)');
add_block([LOG 'Relational Operator'], [P 'eq6'], 'Position', [560 395 600 425]);
set_param([P 'eq6'], 'Operator', '==');
add_block([MTH 'Add'], [P 'inc'], 'Position', [560 430 600 470]);
set_param([P 'inc'], 'Inputs', '++', 'OutDataTypeStr', 'fixdt(0,3,0)');
add_block([SRT 'Switch'], [P 'wsw'], 'Position', [640 420 670 460]);
set_param([P 'wsw'], 'Criteria', 'u2 ~= 0', ...
    'OutDataTypeStr', 'fixdt(0,3,0)');
add_block([SRT 'Switch'], [P 'msw'], 'Position', [800 60 830 100]);
set_param([P 'msw'], 'Criteria', 'u2 ~= 0', ...
    'OutDataTypeStr', 'fixdt(0,3,0)');

% Seal flag
add_block([LOG 'Logical Operator'], [P 'sa'], 'Position', [700 300 740 340]);
set_param([P 'sa'], 'Operator', 'AND', 'Inputs', '2');
add_block([SAT 'Data Type Conversion'], [P 'sconv'], 'Position', [780 300 820 320]);
set_param([P 'sconv'], 'OutDataTypeStr', 'fixdt(0,2,0)');

% Wiring
add_line(mdl, 'beam/1', 'ge/1', 'autorouting', 'on');
add_line(mdl, 'c25/1', 'ge/2', 'autorouting', 'on');
add_line(mdl, 'ge/1', 'd1/1', 'autorouting', 'on');
add_line(mdl, 'd1/1', 'd2/1', 'autorouting', 'on');
add_line(mdl, 'd1/1', 'nd/1', 'autorouting', 'on');
add_line(mdl, 'd2/1', 'nd/2', 'autorouting', 'on');
add_line(mdl, 'ge/1', 'q/1', 'autorouting', 'on');
add_line(mdl, 'nd/1', 'q/2', 'autorouting', 'on');
add_line(mdl, 'pd/1', 'eq6/1', 'autorouting', 'on');
add_line(mdl, 'c6/1', 'eq6/2', 'autorouting', 'on');
add_line(mdl, 'pd/1', 'inc/1', 'autorouting', 'on');
add_line(mdl, 'one/1', 'inc/2', 'autorouting', 'on');
add_line(mdl, 'zero/1', 'wsw/1', 'autorouting', 'on');
add_line(mdl, 'eq6/1', 'wsw/2', 'autorouting', 'on');
add_line(mdl, 'inc/1', 'wsw/3', 'autorouting', 'on');
add_line(mdl, 'wsw/1', 'msw/1', 'autorouting', 'on');
add_line(mdl, 'q/1', 'msw/2', 'autorouting', 'on');
add_line(mdl, 'pd/1', 'msw/3', 'autorouting', 'on');
add_line(mdl, 'msw/1', 'pd/1', 'autorouting', 'on');
add_line(mdl, 'msw/1', 'pocket/1', 'autorouting', 'on');
add_line(mdl, 'q/1', 'sa/1', 'autorouting', 'on');
add_line(mdl, 'eq6/1', 'sa/2', 'autorouting', 'on');
add_line(mdl, 'sa/1', 'sconv/1', 'autorouting', 'on');
add_line(mdl, 'sconv/1', 'seal/1', 'autorouting', 'on');
end

function local_delay(P, name, ~)
% Unit Delay inherits its data type from its input; initial state 0.
set_param([P name], 'InitialCondition', '0', 'SampleTime', '0.125');
end
