function mdl = build()
% Condenser alarm retention: three-lane discrete alarm latch, Ts = 0.5 s.
% head  : fixdt(0,11,4) [3] kPa   (stored word n = n*2^-4 kPa)
% accept: fixdt(0,3,0) scalar
% alarm : fixdt(0,3,0) [3]
% Rule per lane: on if head_k>=6.5 and head_{k-1}>=6.5; off if head_k<4 and accept==1;
% otherwise hold. Preceding head and lamp state start at 0 / off.
mdl = 'condenser_alarm';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'StopTime', '20');

T = 0.5;
% ---- root ports
add_block('simulink/Sources/In1', [mdl '/head'], 'Port', '1', ...
    'PortDimensions', '[3]', 'OutDataTypeStr', 'fixdt(0,11,4)', 'SampleTime', num2str(T), ...
    'Position', [30 60 60 74]);
add_block('simulink/Sources/In1', [mdl '/accept'], 'Port', '2', ...
    'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(0,3,0)', 'SampleTime', num2str(T), ...
    'Position', [30 230 60 244]);
add_block('simulink/Sinks/Out1', [mdl '/alarm'], 'Port', '1', ...
    'PortDimensions', '[3]', 'OutDataTypeStr', 'fixdt(0,3,0)', 'SampleTime', num2str(T), ...
    'Position', [900 150 930 164]);

% ---- previous pressure register (initial 0)
add_block('simulink/Discrete/Unit Delay', [mdl '/prevHead'], 'InitialCondition', '0', ...
    'SampleTime', num2str(T), 'Position', [130 20 170 50]);

% ---- comparisons
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/hiNow'], ...
    'RelOp', '>=', 'const', '6.5', 'Position', [130 60 200 90]);
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/hiPrev'], ...
    'RelOp', '>=', 'const', '6.5', 'Position', [130 100 200 130]);
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/lowNow'], ...
    'RelOp', '<', 'const', '4', 'Position', [130 150 200 180]);
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/acceptOne'], ...
    'RelOp', '==', 'const', '1', 'Position', [130 230 200 260]);

% ---- logic
add_block('simulink/Logic and Bit Operations/Logical Operator', [mdl '/setCond'], ...
    'Operator', 'AND', 'Inputs', '2', 'Position', [250 80 290 120]);
add_block('simulink/Logic and Bit Operations/Logical Operator', [mdl '/clearCond'], ...
    'Operator', 'AND', 'Inputs', '2', 'Position', [250 190 290 230]);
add_block('simulink/Logic and Bit Operations/Logical Operator', [mdl '/notClear'], ...
    'Operator', 'NOT', 'Inputs', '1', 'Position', [330 190 360 220]);
add_block('simulink/Logic and Bit Operations/Logical Operator', [mdl '/hold'], ...
    'Operator', 'AND', 'Inputs', '2', 'Position', [400 240 440 280]);
add_block('simulink/Logic and Bit Operations/Logical Operator', [mdl '/nextState'], ...
    'Operator', 'OR', 'Inputs', '2', 'Position', [500 120 540 160]);

% ---- lamp state register (initial off)
add_block('simulink/Discrete/Unit Delay', [mdl '/lampState'], 'InitialCondition', 'false', ...
    'SampleTime', num2str(T), 'Position', [580 260 620 290]);

% ---- output conversion
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/toAlarm'], ...
    'OutDataTypeStr', 'fixdt(0,3,0)', 'Position', [760 140 820 170]);

% ---- wiring
add_line(mdl, 'head/1', 'prevHead/1');
add_line(mdl, 'head/1', 'hiNow/1');
add_line(mdl, 'prevHead/1', 'hiPrev/1');
add_line(mdl, 'head/1', 'lowNow/1');
add_line(mdl, 'accept/1', 'acceptOne/1');
add_line(mdl, 'hiNow/1', 'setCond/1');
add_line(mdl, 'hiPrev/1', 'setCond/2');
add_line(mdl, 'lowNow/1', 'clearCond/1');
add_line(mdl, 'acceptOne/1', 'clearCond/2');
add_line(mdl, 'clearCond/1', 'notClear/1');
add_line(mdl, 'lampState/1', 'hold/1');
add_line(mdl, 'notClear/1', 'hold/2');
add_line(mdl, 'setCond/1', 'nextState/1');
add_line(mdl, 'hold/1', 'nextState/2');
add_line(mdl, 'nextState/1', 'lampState/1');
add_line(mdl, 'nextState/1', 'toAlarm/1');
add_line(mdl, 'toAlarm/1', 'alarm/1');

end
