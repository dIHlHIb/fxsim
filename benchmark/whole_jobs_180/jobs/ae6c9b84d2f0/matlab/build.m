function mdl = build()
%BUILD  Gangway twist annunciator: returns the name of a loaded model.
%   Pure combinational discrete logic (no states), sample time 0.25 s.
%   Output = 0 if |portBend| < 1.25 and |starBend| < 1.25; otherwise the
%   signed value of the input with larger magnitude (portBend on a tie),
%   limited to [-6.5, 6.5].  All signals are fixdt(1,16,6) except the
%   internal magnitudes, which use fixdt(1,17,6) so |x| is always exact.

mdl = 'gangway_twist_annunciator';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'StopTime', '10', 'SaveOutput', 'on', ...
    'OutputSaveName', 'yout', 'SaveFormat', 'Array');

T = 'fixdt(1,16,6)';
M = 'fixdt(1,17,6)';

% Root inports
add_block('simulink/Sources/In1', [mdl '/portBend'], 'Position', [30 40 60 54]);
set_param([mdl '/portBend'], 'OutDataTypeStr', T, 'SampleTime', '0.25', ...
    'PortDimensions', '1');
add_block('simulink/Sources/In1', [mdl '/starBend'], 'Position', [30 140 60 154]);
set_param([mdl '/starBend'], 'Port', '2', 'OutDataTypeStr', T, ...
    'SampleTime', '0.25', 'PortDimensions', '1');

% Magnitudes
add_block('simulink/Math Operations/Abs', [mdl '/absPort'], 'Position', [120 30 160 65]);
set_param([mdl '/absPort'], 'OutDataTypeStr', M);
add_block('simulink/Math Operations/Abs', [mdl '/absStar'], 'Position', [120 130 160 165]);
set_param([mdl '/absStar'], 'OutDataTypeStr', M);

% Dead-band tests: |x| < 1.25 (1.25 is exact in fixdt(1,16,6))
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/portSmall'], ...
    'Position', [200 20 250 50]);
set_param([mdl '/portSmall'], 'relop', '<', 'const', '1.25');
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/starSmall'], ...
    'Position', [200 120 250 150]);
set_param([mdl '/starSmall'], 'relop', '<', 'const', '1.25');
add_block('simulink/Logic and Bit Operations/Logical Operator', [mdl '/bothSmall'], ...
    'Position', [290 60 330 100]);
set_param([mdl '/bothSmall'], 'Operator', 'AND', 'Inputs', '2');

% Larger-magnitude choice: portBend when |portBend| >= |starBend|
add_block('simulink/Logic and Bit Operations/Relational Operator', [mdl '/portWins'], ...
    'Position', [200 200 240 230]);
set_param([mdl '/portWins'], 'Operator', '>=');
add_block('simulink/Signal Routing/Switch', [mdl '/pickLarger'], 'Position', [380 60 420 120]);
set_param([mdl '/pickLarger'], 'Criteria', 'u2 ~= 0', 'Threshold', '0');

% Zero when both are small
add_block('simulink/Sources/Constant', [mdl '/zeroVal'], 'Position', [380 170 410 190]);
set_param([mdl '/zeroVal'], 'Value', '0', 'OutDataTypeStr', T, 'SampleTime', 'inf');
add_block('simulink/Signal Routing/Switch', [mdl '/zeroOrPick'], 'Position', [460 100 500 160]);
set_param([mdl '/zeroOrPick'], 'Criteria', 'u2 ~= 0', 'Threshold', '0');

% Limit to [-6.5, 6.5]
add_block('simulink/Discontinuities/Saturation', [mdl '/limit'], 'Position', [540 110 590 150]);
set_param([mdl '/limit'], 'UpperLimit', '6.5', 'LowerLimit', '-6.5', ...
    'OutDataTypeStr', T);

% Root outport
add_block('simulink/Sinks/Out1', [mdl '/pointer'], 'Position', [640 120 670 134]);
set_param([mdl '/pointer'], 'Port', '1', 'SampleTime', '0.25');

% Wiring
add_line(mdl, 'portBend/1', 'absPort/1');
add_line(mdl, 'starBend/1', 'absStar/1');
add_line(mdl, 'portBend/1', 'pickLarger/1');
add_line(mdl, 'starBend/1', 'pickLarger/3');
add_line(mdl, 'absPort/1', 'portSmall/1');
add_line(mdl, 'absStar/1', 'starSmall/1');
add_line(mdl, 'portSmall/1', 'bothSmall/1');
add_line(mdl, 'starSmall/1', 'bothSmall/2');
add_line(mdl, 'absPort/1', 'portWins/1');
add_line(mdl, 'absStar/1', 'portWins/2');
add_line(mdl, 'portWins/1', 'pickLarger/2');
add_line(mdl, 'zeroVal/1', 'zeroOrPick/1');
add_line(mdl, 'bothSmall/1', 'zeroOrPick/2');
add_line(mdl, 'pickLarger/1', 'zeroOrPick/3');
add_line(mdl, 'zeroOrPick/1', 'limit/1');
add_line(mdl, 'limit/1', 'pointer/1');

set_param(mdl, 'SimulationCommand', 'update');
end
