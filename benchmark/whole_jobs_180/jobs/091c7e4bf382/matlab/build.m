function mdl = build()
% Carton split-gate router. Purely combinational (no state, no latency),
% all blocks run at the 0.5 s sample period of the root ports.
mdl = 'cartonSplitGate';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'StopTime', '10');

B = @(name) [mdl '/' name];
add_blk = @(lib, name) add_block(lib, B(name), 'MakeNameUnique', 'off');

% ---- root inports (order 1..3)
inNames = {'parcel', 'leftBay', 'rightBay'};
for k = 1:3
    add_blk('simulink/Sources/In1', inNames{k});
    set_param(B(inNames{k}), 'Port', num2str(k), 'OutDataTypeStr', 'fixdt(0,10,3)', ...
        'SampleTime', '0.5', 'PortDimensions', '1');
end

% ---- convert inputs to double (exact: all values are multiples of 1/8)
for k = 1:3
    nm = ['toD_' inNames{k}];
    add_blk('simulink/Signal Attributes/Data Type Conversion', nm);
    set_param(B(nm), 'OutDataTypeStr', 'double');
    add_line(mdl, [inNames{k} '/1'], [nm '/1']);
end

% ---- required width = parcel + 5/8 cm
add_blk('simulink/Math Operations/Bias', 'req');
set_param(B('req'), 'Bias', '0.625');
add_line(mdl, 'toD_parcel/1', 'req/1');

% ---- fit tests: opening >= required width
add_blk('simulink/Logic and Bit Operations/Relational Operator', 'fitL');
set_param(B('fitL'), 'Operator', '>=');
add_line(mdl, 'toD_leftBay/1', 'fitL/1');
add_line(mdl, 'req/1', 'fitL/2');

add_blk('simulink/Logic and Bit Operations/Relational Operator', 'fitR');
set_param(B('fitR'), 'Operator', '>=');
add_line(mdl, 'toD_rightBay/1', 'fitR/1');
add_line(mdl, 'req/1', 'fitR/2');

% ---- left preferred on tie: left is chosen over right if L <= R
add_blk('simulink/Logic and Bit Operations/Relational Operator', 'leftLE');
set_param(B('leftLE'), 'Operator', '<=');
add_line(mdl, 'toD_leftBay/1', 'leftLE/1');
add_line(mdl, 'toD_rightBay/1', 'leftLE/2');

add_blk('simulink/Logic and Bit Operations/Logical Operator', 'notFitR');
set_param(B('notFitR'), 'Operator', 'NOT');
add_line(mdl, 'fitR/1', 'notFitR/1');

add_blk('simulink/Logic and Bit Operations/Logical Operator', 'prefOr');
set_param(B('prefOr'), 'Operator', 'OR', 'Inputs', '2');
add_line(mdl, 'notFitR/1', 'prefOr/1');
add_line(mdl, 'leftLE/1', 'prefOr/2');

% chooseL = fitL AND (NOT fitR OR L<=R)
add_blk('simulink/Logic and Bit Operations/Logical Operator', 'chooseL');
set_param(B('chooseL'), 'Operator', 'AND', 'Inputs', '2');
add_line(mdl, 'fitL/1', 'chooseL/1');
add_line(mdl, 'prefOr/1', 'chooseL/2');

% chooseR = fitR AND NOT chooseL
add_blk('simulink/Logic and Bit Operations/Logical Operator', 'notChooseL');
set_param(B('notChooseL'), 'Operator', 'NOT');
add_line(mdl, 'chooseL/1', 'notChooseL/1');

add_blk('simulink/Logic and Bit Operations/Logical Operator', 'chooseR');
set_param(B('chooseR'), 'Operator', 'AND', 'Inputs', '2');
add_line(mdl, 'fitR/1', 'chooseR/1');
add_line(mdl, 'notChooseL/1', 'chooseR/2');

% ---- route code: 1 left, 2 right, 0 neither
add_blk('simulink/Signal Routing/Switch', 'codeR');
set_param(B('codeR'), 'Criteria', 'u2 > Threshold');
add_blk('simulink/Sources/Constant', 'c2');
set_param(B('c2'), 'Value', '2', 'OutDataTypeStr', 'double', 'SampleTime', '-1');
add_blk('simulink/Sources/Constant', 'c0');
set_param(B('c0'), 'Value', '0', 'OutDataTypeStr', 'double', 'SampleTime', '-1');
add_blk('simulink/Sources/Constant', 'c1');
set_param(B('c1'), 'Value', '1', 'OutDataTypeStr', 'double', 'SampleTime', '-1');
add_line(mdl, 'c2/1', 'codeR/1');
add_line(mdl, 'chooseR/1', 'codeR/2');
add_line(mdl, 'c0/1', 'codeR/3');

add_blk('simulink/Signal Routing/Switch', 'codeL');
set_param(B('codeL'), 'Criteria', 'u2 > Threshold');
add_line(mdl, 'c1/1', 'codeL/1');
add_line(mdl, 'chooseL/1', 'codeL/2');
add_line(mdl, 'codeR/1', 'codeL/3');

add_blk('simulink/Signal Attributes/Data Type Conversion', 'bayCast');
set_param(B('bayCast'), 'OutDataTypeStr', 'fixdt(0,3,0)');
add_line(mdl, 'codeL/1', 'bayCast/1');

% ---- selected opening: left -> L, right -> R, neither -> max(L,R)
add_blk('simulink/Math Operations/MinMax', 'maxLR');
set_param(B('maxLR'), 'Function', 'max', 'Inputs', '2');
add_line(mdl, 'toD_leftBay/1', 'maxLR/1');
add_line(mdl, 'toD_rightBay/1', 'maxLR/2');

add_blk('simulink/Signal Routing/Switch', 'selR');
set_param(B('selR'), 'Criteria', 'u2 > Threshold');
add_line(mdl, 'toD_rightBay/1', 'selR/1');
add_line(mdl, 'chooseR/1', 'selR/2');
add_line(mdl, 'maxLR/1', 'selR/3');

add_blk('simulink/Signal Routing/Switch', 'selL');
set_param(B('selL'), 'Criteria', 'u2 > Threshold');
add_line(mdl, 'toD_leftBay/1', 'selL/1');
add_line(mdl, 'chooseL/1', 'selL/2');
add_line(mdl, 'selR/1', 'selL/3');

% ---- clearance = selected - required width (signed shortfall allowed)
add_blk('simulink/Math Operations/Sum', 'clearSum');
set_param(B('clearSum'), 'Inputs', '+-');
add_line(mdl, 'selL/1', 'clearSum/1');
add_line(mdl, 'req/1', 'clearSum/2');

add_blk('simulink/Signal Attributes/Data Type Conversion', 'clearCast');
set_param(B('clearCast'), 'OutDataTypeStr', 'fixdt(1,12,3)');
add_line(mdl, 'clearSum/1', 'clearCast/1');

% ---- root outports (order 1..2)
add_blk('simulink/Sinks/Out1', 'bay');
set_param(B('bay'), 'Port', '1', 'SampleTime', '0.5');
add_line(mdl, 'bayCast/1', 'bay/1');

add_blk('simulink/Sinks/Out1', 'clearance');
set_param(B('clearance'), 'Port', '2', 'SampleTime', '0.5');
add_line(mdl, 'clearCast/1', 'clearance/1');

try
    Simulink.BlockDiagram.arrangeSystem(mdl);
catch
end
end
