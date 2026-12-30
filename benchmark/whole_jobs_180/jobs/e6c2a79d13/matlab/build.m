function mdl = build()
%BUILD Dock inspection tally: returns name of a loaded Simulink model.
%   Discrete model, fixed step T = 0.25 s, built from ordinary blocks.
%   Mass    : fixdt(1,11,4)  -> arrival when Mass >= 6 kg (word >= 96)
%   Stamp   : fixdt(0,3,1)   -> credit when decoded value == 1 (word 2)
%   Tally   : fixdt(0,5,1)   -> integer count 0..15 (word = 2*count)

mdl = 'dock_tally';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'StopTime', '10', 'SaveOutput', 'on', ...
    'SaveFormat', 'Dataset');

T = '0.25';
L = 'simulink/Logic and Bit Operations/';
D = 'simulink/Discrete/';
S = 'simulink/Signal Attributes/';
M = 'simulink/Math Operations/';
C = 'simulink/Discontinuities/';

% root ports
add_block('simulink/Sources/In1', [mdl '/Mass'], 'Port', '1', ...
    'OutDataTypeStr', 'fixdt(1,11,4)', 'SampleTime', T, ...
    'PortDimensions', '1');
add_block('simulink/Sources/In1', [mdl '/Stamp'], 'Port', '2', ...
    'OutDataTypeStr', 'fixdt(0,3,1)', 'SampleTime', T, ...
    'PortDimensions', '1');
add_block('simulink/Sinks/Out1', [mdl '/Tally'], 'Port', '1', ...
    'OutDataTypeStr', 'fixdt(0,5,1)', 'SampleTime', T, ...
    'PortDimensions', '1');

% arrival detection: at-or-above 6 kg now, and below 6 kg on previous tick
add_block([L 'Compare To Constant'], [mdl '/AtOrAbove6'], ...
    'relop', '>=', 'const', '6');
add_block([D 'Unit Delay'], [mdl '/PrevAtOrAbove6'], ...
    'InitialCondition', '0', 'SampleTime', T);
add_block([L 'Logical Operator'], [mdl '/NotPrev'], ...
    'Operator', 'NOT');
add_block([L 'Logical Operator'], [mdl '/Arrival'], ...
    'Operator', 'AND', 'Inputs', '2');

% stamp decoded value equal to 1
add_block([L 'Compare To Constant'], [mdl '/StampIsOne'], ...
    'relop', '==', 'const', '1');

% credit on arrival with a valid stamp
add_block([L 'Logical Operator'], [mdl '/Credit'], ...
    'Operator', 'AND', 'Inputs', '2');
add_block([S 'Data Type Conversion'], [mdl '/CreditToDouble'], ...
    'OutDataTypeStr', 'double');

% clamped integer tally
add_block([M 'Sum'], [mdl '/CountSum'], 'Inputs', '++', ...
    'IconShape', 'rectangular');
add_block([C 'Saturation'], [mdl '/Clamp15'], ...
    'UpperLimit', '15', 'LowerLimit', '0');
add_block([D 'Unit Delay'], [mdl '/CountState'], ...
    'InitialCondition', '0', 'SampleTime', T);
add_block([S 'Data Type Conversion'], [mdl '/TallyToOutType'], ...
    'OutDataTypeStr', 'fixdt(0,5,1)');

% wiring
add_line(mdl, 'Mass/1', 'AtOrAbove6/1');
add_line(mdl, 'AtOrAbove6/1', 'PrevAtOrAbove6/1');
add_line(mdl, 'PrevAtOrAbove6/1', 'NotPrev/1');
add_line(mdl, 'AtOrAbove6/1', 'Arrival/1');
add_line(mdl, 'NotPrev/1', 'Arrival/2');

add_line(mdl, 'Stamp/1', 'StampIsOne/1');

add_line(mdl, 'Arrival/1', 'Credit/1');
add_line(mdl, 'StampIsOne/1', 'Credit/2');
add_line(mdl, 'Credit/1', 'CreditToDouble/1');

add_line(mdl, 'CountState/1', 'CountSum/1');
add_line(mdl, 'CreditToDouble/1', 'CountSum/2');
add_line(mdl, 'CountSum/1', 'Clamp15/1');
add_line(mdl, 'Clamp15/1', 'CountState/1');
add_line(mdl, 'Clamp15/1', 'TallyToOutType/1');
add_line(mdl, 'TallyToOutType/1', 'Tally/1');
end
