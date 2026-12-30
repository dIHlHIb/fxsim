function mdl = build()
% Cam-stroke force gate. Discrete, fixed step 0.0078125 s, no test stimulus.
%   armed state (initially 0):
%     Pickup <= -0.75 V      -> armed = 1
%     -0.75 < Pickup < 1.25  -> armed unchanged
%     Pickup >= 1.25 V       -> armed = 0 (consumed, regardless of Grant)
%   Strobe = 1 and Sample = Reading only on a high tick that was armed
%   before the tick and has Grant = 1; zero otherwise.
Ts = 0.0078125;
mdl = 'cam_stroke_gate';
if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts), 'SaveOutput', 'off', 'SaveFormat', 'Dataset');

L = 'simulink/Logic and Bit Operations/Logical Operator';
R = 'simulink/Logic and Bit Operations/Relational Operator';
K = 'simulink/Sources/Constant';
D = 'simulink/Discrete/Unit Delay';
C = 'simulink/Signal Attributes/Data Type Conversion';
S = 'simulink/Signal Routing/Switch';

% --- root inports (order: Pickup, Grant, Reading) ---
inP = add_block('simulink/Sources/In1', [mdl '/Pickup'], 'Position', [20 40 50 54]);
set_param(inP, 'OutDataTypeStr', 'fixdt(1,7,3)', 'PortDimensions', '1', 'SampleTime', num2str(Ts));
inG = add_block('simulink/Sources/In1', [mdl '/Grant'], 'Position', [20 200 50 214]);
set_param(inG, 'OutDataTypeStr', 'fixdt(0,2,0)', 'PortDimensions', '1', 'SampleTime', num2str(Ts));
inR = add_block('simulink/Sources/In1', [mdl '/Reading'], 'Position', [20 330 50 344]);
set_param(inR, 'OutDataTypeStr', 'fixdt(1,11,6)', 'PortDimensions', '1', 'SampleTime', num2str(Ts));

% --- pickup thresholds (exact: -0.75 = -6*2^-3, 1.25 = 10*2^-3) ---
kLo = add_block(K, [mdl '/Const_m0p75'], 'Position', [100 70 130 90]);
set_param(kLo, 'Value', '-0.75', 'OutDataTypeStr', 'fixdt(1,7,3)', 'SampleTime', num2str(Ts));
rSet = add_block(R, [mdl '/SetCond'], 'Position', [160 40 200 70]);
set_param(rSet, 'Operator', '<=');

kHi = add_block(K, [mdl '/Const_1p25'], 'Position', [100 110 130 130]);
set_param(kHi, 'Value', '1.25', 'OutDataTypeStr', 'fixdt(1,7,3)', 'SampleTime', num2str(Ts));
rClr = add_block(R, [mdl '/ClrCond'], 'Position', [160 100 200 130]);
set_param(rClr, 'Operator', '>=');

kZ = add_block(K, [mdl '/Const_0g'], 'Position', [100 190 130 210]);
set_param(kZ, 'Value', '0', 'OutDataTypeStr', 'fixdt(0,2,0)', 'SampleTime', num2str(Ts));
rGr = add_block(R, [mdl '/GrantCond'], 'Position', [160 190 200 220]);
set_param(rGr, 'Operator', '~=');

% --- arming state ---
uD = add_block(D, [mdl '/ArmedState'], 'Position', [400 150 440 180]);
set_param(uD, 'InitialCondition', '0', 'SampleTime', num2str(Ts));
nClr = add_block(L, [mdl '/NotClr'], 'Position', [260 110 290 130]);
set_param(nClr, 'Operator', 'NOT', 'Inputs', '1');
aKeep = add_block(L, [mdl '/Keep'], 'Position', [320 150 350 180]);
set_param(aKeep, 'Operator', 'AND', 'Inputs', '2');
oNext = add_block(L, [mdl '/ArmedNext'], 'Position', [340 40 370 70]);
set_param(oNext, 'Operator', 'OR', 'Inputs', '2');

% --- strobe: high tick, armed before the tick, grant ---
aFire = add_block(L, [mdl '/Fire'], 'Position', [300 230 340 270]);
set_param(aFire, 'Operator', 'AND', 'Inputs', '3');

% --- outputs ---
cStrobe = add_block(C, [mdl '/StrobeConv'], 'Position', [480 230 530 260]);
set_param(cStrobe, 'OutDataTypeStr', 'fixdt(0,2,0)');
outS = add_block('simulink/Sinks/Out1', [mdl '/Strobe'], 'Position', [600 230 630 244]);
set_param(outS, 'OutDataTypeStr', 'fixdt(0,2,0)', 'PortDimensions', '1');

kSamp0 = add_block(K, [mdl '/Const_0s'], 'Position', [400 320 430 340]);
set_param(kSamp0, 'Value', '0', 'OutDataTypeStr', 'fixdt(1,11,6)', 'SampleTime', num2str(Ts));
sw = add_block(S, [mdl '/SampleSwitch'], 'Position', [460 310 500 360]);
set_param(sw, 'Criteria', 'u2 > Threshold', 'Threshold', '0');
cSamp = add_block(C, [mdl '/SampleConv'], 'Position', [530 320 580 350]);
set_param(cSamp, 'OutDataTypeStr', 'fixdt(1,11,6)');
outQ = add_block('simulink/Sinks/Out1', [mdl '/Sample'], 'Position', [620 320 650 334]);
set_param(outQ, 'OutDataTypeStr', 'fixdt(1,11,6)', 'PortDimensions', '1');

% --- wiring ---
add_line(mdl, 'Pickup/1', 'SetCond/1');
add_line(mdl, 'Const_m0p75/1', 'SetCond/2');
add_line(mdl, 'Pickup/1', 'ClrCond/1');
add_line(mdl, 'Const_1p25/1', 'ClrCond/2');
add_line(mdl, 'Grant/1', 'GrantCond/1');
add_line(mdl, 'Const_0g/1', 'GrantCond/2');

add_line(mdl, 'ClrCond/1', 'NotClr/1');
add_line(mdl, 'ArmedState/1', 'Keep/1');
add_line(mdl, 'NotClr/1', 'Keep/2');
add_line(mdl, 'SetCond/1', 'ArmedNext/1');
add_line(mdl, 'Keep/1', 'ArmedNext/2');
add_line(mdl, 'ArmedNext/1', 'ArmedState/1');

add_line(mdl, 'ClrCond/1', 'Fire/1');
add_line(mdl, 'ArmedState/1', 'Fire/2');
add_line(mdl, 'GrantCond/1', 'Fire/3');

add_line(mdl, 'Fire/1', 'StrobeConv/1');
add_line(mdl, 'StrobeConv/1', 'Strobe/1');

add_line(mdl, 'Reading/1', 'SampleSwitch/1');
add_line(mdl, 'Fire/1', 'SampleSwitch/2');
add_line(mdl, 'Const_0s/1', 'SampleSwitch/3');
add_line(mdl, 'SampleSwitch/1', 'SampleConv/1');
add_line(mdl, 'SampleConv/1', 'Sample/1');
end
