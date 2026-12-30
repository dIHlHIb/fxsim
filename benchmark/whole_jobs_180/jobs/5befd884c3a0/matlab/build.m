function mdl = build()
%BUILD Build the drying-tunnel blower / reserve controller and return its name.
%   Discrete model, FixedStepDiscrete with fixed step 0.5 s. Root ports:
%     In  1 Excess  fixdt(1,9,3)  0.5 s     (degC above target)
%     In  2 Control fixdt(0,2,0)  0.5 s     (0 pause, 1 produce, 2 re-prime)
%     Out 1 Blower  fixdt(0,7,5)  0.5 s     (V)
%     Out 2 Reserve fixdt(0,7,5)  0.5 s     (V, reserve entering next tick)
%   Produce: request R = z + 0.5*Excess, Blower = clamp(R,0,3). The reserve
%   becomes clamp(z + 0.25*Excess,0,3) unless R is strictly beyond 3 V with
%   positive Excess or strictly below 0 V with negative Excess, in which case
%   it is frozen. Pause keeps the reserve; re-prime sets it to 0.5 V; both
%   force Blower to 0. Any other Control value behaves as pause.
%   Internal arithmetic is double on exact dyadic values (no rounding occurs).

mdl = 'dryer_blower';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'StopTime', '10');

% ---- root inports ----------------------------------------------------------
addB(mdl, 'Excess', 'simulink/Sources/In1', [20 40 50 54], ...
    {'Port', '1', 'OutDataTypeStr', 'fixdt(1,9,3)', 'SampleTime', '0.5', 'PortDimensions', '1'});
addB(mdl, 'Control', 'simulink/Sources/In1', [20 300 50 314], ...
    {'Port', '2', 'OutDataTypeStr', 'fixdt(0,2,0)', 'SampleTime', '0.5', 'PortDimensions', '1'});

% ---- double views of the inputs and the reserve state -------------------------
addB(mdl, 'E_d', 'simulink/Signal Attributes/Data Type Conversion', [110 40 150 54], ...
    {'OutDataTypeStr', 'double'});
addB(mdl, 'C_d', 'simulink/Signal Attributes/Data Type Conversion', [110 300 150 314], ...
    {'OutDataTypeStr', 'double'});
addB(mdl, 'ResDelay', 'simulink/Discrete/Unit Delay', [110 170 140 200], ...
    {'InitialCondition', '0.5', 'SampleTime', '0.5'});

% ---- production arithmetic -----------------------------------------------
addB(mdl, 'HalfE', 'simulink/Math Operations/Gain', [190 40 230 70], {'Gain', '0.5'});
addB(mdl, 'QuarterE', 'simulink/Math Operations/Gain', [190 90 230 120], {'Gain', '0.25'});
addB(mdl, 'Req', 'simulink/Math Operations/Sum', [270 40 290 70], {'Inputs', '++'});
addB(mdl, 'ResPlus', 'simulink/Math Operations/Sum', [270 90 290 120], {'Inputs', '++'});
addB(mdl, 'BlowerSat', 'simulink/Discontinuities/Saturation', [330 40 370 70], ...
    {'UpperLimit', '3', 'LowerLimit', '0'});
addB(mdl, 'ResSat', 'simulink/Discontinuities/Saturation', [330 90 370 120], ...
    {'UpperLimit', '3', 'LowerLimit', '0'});

% ---- freeze decision -------------------------------------------------------
addB(mdl, 'EPos', 'simulink/Logic and Bit Operations/Compare To Constant', [190 150 230 170], ...
    {'relop', '>', 'const', '0'});
addB(mdl, 'ENeg', 'simulink/Logic and Bit Operations/Compare To Constant', [190 180 230 200], ...
    {'relop', '<', 'const', '0'});
addB(mdl, 'RHi', 'simulink/Logic and Bit Operations/Compare To Constant', [270 150 310 170], ...
    {'relop', '>', 'const', '3'});
addB(mdl, 'RLo', 'simulink/Logic and Bit Operations/Compare To Constant', [270 180 310 200], ...
    {'relop', '<', 'const', '0'});
addB(mdl, 'AndPos', 'simulink/Logic and Bit Operations/Logical Operator', [350 150 380 170], ...
    {'Operator', 'AND', 'Inputs', '2'});
addB(mdl, 'AndNeg', 'simulink/Logic and Bit Operations/Logical Operator', [350 180 380 200], ...
    {'Operator', 'AND', 'Inputs', '2'});
addB(mdl, 'Freeze', 'simulink/Logic and Bit Operations/Logical Operator', [410 165 440 195], ...
    {'Operator', 'OR', 'Inputs', '2'});
addB(mdl, 'ResProdSel', 'simulink/Signal Routing/Switch', [470 90 500 130], ...
    {'Criteria', 'u2 ~= 0'});

% ---- mode decode and output selection ----------------------------------------
addB(mdl, 'IsProd', 'simulink/Logic and Bit Operations/Compare To Constant', [190 300 230 320], ...
    {'relop', '==', 'const', '1'});
addB(mdl, 'IsPrime', 'simulink/Logic and Bit Operations/Compare To Constant', [190 340 230 360], ...
    {'relop', '==', 'const', '2'});
addB(mdl, 'Half', 'simulink/Sources/Constant', [470 250 500 270], {'Value', '0.5'});
addB(mdl, 'Zero', 'simulink/Sources/Constant', [470 330 500 350], {'Value', '0'});
addB(mdl, 'ResModeSel', 'simulink/Signal Routing/Switch', [530 200 560 240], ...
    {'Criteria', 'u2 ~= 0'});
addB(mdl, 'ResNextSel', 'simulink/Signal Routing/Switch', [590 120 620 170], ...
    {'Criteria', 'u2 ~= 0'});
addB(mdl, 'BlowerSel', 'simulink/Signal Routing/Switch', [530 40 560 80], ...
    {'Criteria', 'u2 ~= 0'});

% ---- outputs on the port grid ------------------------------------------------
addB(mdl, 'ToBlower', 'simulink/Signal Attributes/Data Type Conversion', [660 50 700 70], ...
    {'OutDataTypeStr', 'fixdt(0,7,5)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on'});
addB(mdl, 'ToReserve', 'simulink/Signal Attributes/Data Type Conversion', [660 135 700 155], ...
    {'OutDataTypeStr', 'fixdt(0,7,5)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on'});
addB(mdl, 'Blower', 'simulink/Sinks/Out1', [740 50 770 64], {'Port', '1'});
addB(mdl, 'Reserve', 'simulink/Sinks/Out1', [740 135 770 149], {'Port', '2'});

% ---- wiring ------------------------------------------------------------------
ln(mdl, 'Excess/1', 'E_d/1');
ln(mdl, 'Control/1', 'C_d/1');
ln(mdl, 'E_d/1', 'HalfE/1');
ln(mdl, 'E_d/1', 'QuarterE/1');
ln(mdl, 'ResDelay/1', 'Req/1');
ln(mdl, 'HalfE/1', 'Req/2');
ln(mdl, 'ResDelay/1', 'ResPlus/1');
ln(mdl, 'QuarterE/1', 'ResPlus/2');
ln(mdl, 'Req/1', 'BlowerSat/1');
ln(mdl, 'ResPlus/1', 'ResSat/1');
ln(mdl, 'E_d/1', 'EPos/1');
ln(mdl, 'E_d/1', 'ENeg/1');
ln(mdl, 'Req/1', 'RHi/1');
ln(mdl, 'Req/1', 'RLo/1');
ln(mdl, 'EPos/1', 'AndPos/1');
ln(mdl, 'RHi/1', 'AndPos/2');
ln(mdl, 'ENeg/1', 'AndNeg/1');
ln(mdl, 'RLo/1', 'AndNeg/2');
ln(mdl, 'AndPos/1', 'Freeze/1');
ln(mdl, 'AndNeg/1', 'Freeze/2');
ln(mdl, 'ResDelay/1', 'ResProdSel/1');
ln(mdl, 'Freeze/1', 'ResProdSel/2');
ln(mdl, 'ResSat/1', 'ResProdSel/3');
ln(mdl, 'C_d/1', 'IsProd/1');
ln(mdl, 'C_d/1', 'IsPrime/1');
ln(mdl, 'Half/1', 'ResModeSel/1');
ln(mdl, 'IsPrime/1', 'ResModeSel/2');
ln(mdl, 'ResDelay/1', 'ResModeSel/3');
ln(mdl, 'ResProdSel/1', 'ResNextSel/1');
ln(mdl, 'IsProd/1', 'ResNextSel/2');
ln(mdl, 'ResModeSel/1', 'ResNextSel/3');
ln(mdl, 'BlowerSat/1', 'BlowerSel/1');
ln(mdl, 'IsProd/1', 'BlowerSel/2');
ln(mdl, 'Zero/1', 'BlowerSel/3');
ln(mdl, 'BlowerSel/1', 'ToBlower/1');
ln(mdl, 'ResNextSel/1', 'ToReserve/1');
ln(mdl, 'ToBlower/1', 'Blower/1');
ln(mdl, 'ToReserve/1', 'Reserve/1');
ln(mdl, 'ResNextSel/1', 'ResDelay/1');
end

function addB(mdl, name, lib, pos, params)
blk = [mdl '/' name];
add_block(lib, blk, 'Position', pos);
for k = 1:2:numel(params)
    set_param(blk, params{k}, params{k+1});
end
end

function ln(mdl, src, dst)
add_line(mdl, src, dst, 'autorouting', 'on');
end
