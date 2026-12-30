function name = build()
% Runout triage for a spindle pair (discrete, no state).
% Physical values are carried exactly in double; the stored-word
% conversions at the root ports are exact for every legal value.
name = 'runout_triage';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
load_system(name);

set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StopTime', '10');

% Root inports
inW = [name '/west'];
inE = [name '/east'];
add_block('simulink/Sources/In1', inW, 'Position', [30 40 60 54]);
add_block('simulink/Sources/In1', inE, 'Position', [30 140 60 154]);
set_param(inW, 'OutDataTypeStr', 'fixdt(1,13,5)', 'SampleTime', '0.125', 'PortDimensions', '1');
set_param(inE, 'OutDataTypeStr', 'fixdt(1,13,5)', 'SampleTime', '0.125', 'PortDimensions', '1');

% Convert to double (exact physical values)
cW = [name '/westD'];
cE = [name '/eastD'];
add_block('simulink/Signal Attributes/Data Type Conversion', cW, 'Position', [100 40 140 54]);
add_block('simulink/Signal Attributes/Data Type Conversion', cE, 'Position', [100 140 140 154]);
set_param(cW, 'OutDataTypeStr', 'double');
set_param(cE, 'OutDataTypeStr', 'double');
add_line(name, 'west/1', 'westD/1');
add_line(name, 'east/1', 'eastD/1');

% Magnitudes
absW = [name '/absW'];
absE = [name '/absE'];
add_block('simulink/Math Operations/Abs', absW, 'Position', [180 40 210 60]);
add_block('simulink/Math Operations/Abs', absE, 'Position', [180 140 210 160]);
add_line(name, 'westD/1', 'absW/1');
add_line(name, 'eastD/1', 'absE/1');

% Below-threshold flags: |x| < 1.375 um
ltW = [name '/ltW'];
ltE = [name '/ltE'];
add_block('simulink/Logic and Bit Operations/Compare To Constant', ltW, 'Position', [240 40 290 60]);
add_block('simulink/Logic and Bit Operations/Compare To Constant', ltE, 'Position', [240 140 290 160]);
set_param(ltW, 'relop', '<', 'const', '1.375');
set_param(ltE, 'relop', '<', 'const', '1.375');
add_line(name, 'absW/1', 'ltW/1');
add_line(name, 'absE/1', 'ltE/1');

% none = both below threshold
andNone = [name '/noneAND'];
add_block('simulink/Logic and Bit Operations/Logical Operator', andNone, 'Position', [330 80 360 120]);
set_param(andNone, 'Operator', 'AND', 'Inputs', '2');
add_line(name, 'ltW/1', 'noneAND/1');
add_line(name, 'ltE/1', 'noneAND/2');

% eastPick = |e| >= |w|  (tie goes to east)
geE = [name '/eastPick'];
add_block('simulink/Logic and Bit Operations/Relational Operator', geE, 'Position', [240 200 270 230]);
set_param(geE, 'Operator', '>=');
add_line(name, 'absE/1', 'eastPick/1');
add_line(name, 'absW/1', 'eastPick/2');

% Constants
zExc = [name '/zeroExc'];
zPr = [name '/zeroProbe'];
c2 = [name '/code_west'];
c4 = [name '/code_east'];
add_block('simulink/Sources/Constant', zExc, 'Position', [330 200 360 220]);
add_block('simulink/Sources/Constant', zPr, 'Position', [330 240 360 260]);
add_block('simulink/Sources/Constant', c2, 'Position', [330 280 360 300]);
add_block('simulink/Sources/Constant', c4, 'Position', [330 320 360 340]);
set_param(zExc, 'Value', '0');
set_param(zPr, 'Value', '0');
set_param(c2, 'Value', '1');
set_param(c4, 'Value', '2');

% Selected excursion (signed, original value)
selExc = [name '/selExc'];
add_block('simulink/Signal Routing/Switch', selExc, 'Position', [420 140 450 200]);
set_param(selExc, 'Criteria', 'u2 > Threshold', 'Threshold', '0.5');
add_line(name, 'eastD/1', 'selExc/1');
add_line(name, 'eastPick/1', 'selExc/2');
add_line(name, 'westD/1', 'selExc/3');

% Excursion = 0 when none
exc = [name '/excD'];
add_block('simulink/Signal Routing/Switch', exc, 'Position', [500 120 530 180]);
set_param(exc, 'Criteria', 'u2 > Threshold', 'Threshold', '0.5');
add_line(name, 'zeroExc/1', 'excD/1');
add_line(name, 'noneAND/1', 'excD/2');
add_line(name, 'selExc/1', 'excD/3');

% Probe code: 4 for east, 2 for west
selPr = [name '/selProbe'];
add_block('simulink/Signal Routing/Switch', selPr, 'Position', [420 280 450 340]);
set_param(selPr, 'Criteria', 'u2 > Threshold', 'Threshold', '0.5');
add_line(name, 'code_east/1', 'selProbe/1');
add_line(name, 'eastPick/1', 'selProbe/2');
add_line(name, 'code_west/1', 'selProbe/3');

% Probe = 0 when none
prD = [name '/probeD'];
add_block('simulink/Signal Routing/Switch', prD, 'Position', [500 240 530 300]);
set_param(prD, 'Criteria', 'u2 > Threshold', 'Threshold', '0.5');
add_line(name, 'zeroProbe/1', 'probeD/1');
add_line(name, 'noneAND/1', 'probeD/2');
add_line(name, 'selProbe/1', 'probeD/3');

% Root conversions to the declared stored types (exact values)
cExc = [name '/excFix'];
cPr = [name '/probeFix'];
add_block('simulink/Signal Attributes/Data Type Conversion', cExc, 'Position', [580 140 620 160]);
add_block('simulink/Signal Attributes/Data Type Conversion', cPr, 'Position', [580 260 620 280]);
set_param(cExc, 'OutDataTypeStr', 'fixdt(1,13,5)');
set_param(cPr, 'OutDataTypeStr', 'fixdt(0,5,1)');
add_line(name, 'excD/1', 'excFix/1');
add_line(name, 'probeD/1', 'probeFix/1');

% Root outports
outP = [name '/probe'];
outX = [name '/excursion'];
add_block('simulink/Sinks/Out1', outP, 'Position', [660 260 690 274]);
add_block('simulink/Sinks/Out1', outX, 'Position', [660 140 690 154]);
set_param(outP, 'OutDataTypeStr', 'fixdt(0,5,1)', 'SampleTime', '0.125', 'PortDimensions', '1');
set_param(outX, 'OutDataTypeStr', 'fixdt(1,13,5)', 'SampleTime', '0.125', 'PortDimensions', '1');
add_line(name, 'excFix/1', 'excursion/1');
add_line(name, 'probeFix/1', 'probe/1');
end
