function mdl = build()
%BUILD  Focus carriage with mechanical stops, discrete, period 1/64 s.
%   Builds the model in memory and returns its name (loaded, not saved).
%
%   Internal arithmetic is in displacement words (1/16 mm) in double
%   precision, which is exact for every value that can occur here:
%     d        = aim - p
%     t        = floor((3*d + assist)/8)           round toward -inf
%     request  = clamp(t, -13, 9)                  output even at stops
%     position = clamp(p + request, -208, 208)
%     p(0) = 32 words; p(n+1) = position(n)
%   Root ports: aim, assist (in); position, request (out) with the given
%   fixed-point types, zero offset, sample time 0.015625 s.

Ts = 0.015625;
mdl = 'focus_carriage';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts));

% ---- root inports ------------------------------------------------------
inA = addb(mdl, 'simulink/Sources/In1', 'aim', [20 30 50 44]);
set_param(inA, 'OutDataTypeStr', 'fixdt(1,10,4)', 'PortDimensions', '1', 'SampleTime', num2str(Ts));
inB = addb(mdl, 'simulink/Sources/In1', 'assist', [20 240 50 254]);
set_param(inB, 'OutDataTypeStr', 'fixdt(1,9,4)', 'PortDimensions', '1', 'SampleTime', num2str(Ts));

% ---- inputs to words (real mm value = word/16, so multiply by 16) ----------
cA = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'aimToDouble', [110 30 170 44]);
set_param(cA, 'OutDataTypeStr', 'double');
gA = addb(mdl, 'simulink/Math Operations/Gain', 'aimWords', [200 30 240 44]);
set_param(gA, 'Gain', '16');
cB = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'assistToDouble', [110 240 170 254]);
set_param(cB, 'OutDataTypeStr', 'double');
gB = addb(mdl, 'simulink/Math Operations/Gain', 'assistWords', [200 240 240 254]);
set_param(gB, 'Gain', '16');
ln(mdl, inA, 1, cA, 1);
ln(mdl, cA, 1, gA, 1);
ln(mdl, inB, 1, cB, 1);
ln(mdl, cB, 1, gB, 1);

% ---- state: previous position in words, p(0) = 32 -----------------------------
ud = addb(mdl, 'simulink/Discrete/Unit Delay', 'previousPosition', [400 130 450 150]);
set_param(ud, 'InitialCondition', '32', 'SampleTime', num2str(Ts));

% ---- d = aim - p ;  s = 3*d + assist ;  t = floor(s/8) --------------------------
sD = addb(mdl, 'simulink/Math Operations/Sum', 'aimMinusPosition', [290 30 310 60]);
set_param(sD, 'Inputs', '+-', 'IconShape', 'rectangular');
g3 = addb(mdl, 'simulink/Math Operations/Gain', 'times3', [340 30 370 44]);
set_param(g3, 'Gain', '3');
sS = addb(mdl, 'simulink/Math Operations/Sum', 'addAssist', [390 60 410 90]);
set_param(sS, 'Inputs', '++', 'IconShape', 'rectangular');
g8 = addb(mdl, 'simulink/Math Operations/Gain', 'divideBy8', [440 60 470 74]);
set_param(g8, 'Gain', '0.125');
rf = addb(mdl, 'simulink/Math Operations/Rounding Function', 'floorToWord', [490 60 520 74]);
set_param(rf, 'Operator', 'floor');
sat1 = addb(mdl, 'simulink/Discontinuities/Saturation', 'requestLimit', [540 60 580 80]);
set_param(sat1, 'UpperLimit', '9', 'LowerLimit', '-13');

ln(mdl, gA, 1, sD, 1);
ln(mdl, ud, 1, sD, 2);
ln(mdl, sD, 1, g3, 1);
ln(mdl, g3, 1, sS, 1);
ln(mdl, gB, 1, sS, 2);
ln(mdl, sS, 1, g8, 1);
ln(mdl, g8, 1, rf, 1);
ln(mdl, rf, 1, sat1, 1);

% ---- position = clamp(p + request, -208, 208) -------------------------------------
sP = addb(mdl, 'simulink/Math Operations/Sum', 'positionPlusRequest', [400 170 420 200]);
set_param(sP, 'Inputs', '++', 'IconShape', 'rectangular');
sat2 = addb(mdl, 'simulink/Discontinuities/Saturation', 'positionStops', [450 170 490 190]);
set_param(sat2, 'UpperLimit', '208', 'LowerLimit', '-208');
ln(mdl, ud, 1, sP, 1);
ln(mdl, sat1, 1, sP, 2);
ln(mdl, sP, 1, sat2, 1);
ln(mdl, sat2, 1, ud, 1);

% ---- outputs: words -> mm, then to the output fixed-point types ------------------
gP = addb(mdl, 'simulink/Math Operations/Gain', 'positionMm', [520 170 550 184]);
set_param(gP, 'Gain', '1/16');
gR = addb(mdl, 'simulink/Math Operations/Gain', 'requestMm', [600 80 630 94]);
set_param(gR, 'Gain', '1/16');
ln(mdl, sat2, 1, gP, 1);
ln(mdl, sat1, 1, gR, 1);

cP = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'toPositionType', [570 170 630 184]);
set_param(cP, 'OutDataTypeStr', 'fixdt(1,10,4)');
cR = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'toRequestType', [650 80 710 94]);
set_param(cR, 'OutDataTypeStr', 'fixdt(1,7,4)');
ln(mdl, gP, 1, cP, 1);
ln(mdl, gR, 1, cR, 1);

outP = addb(mdl, 'simulink/Sinks/Out1', 'position', [660 170 690 184]);
set_param(outP, 'OutDataTypeStr', 'fixdt(1,10,4)', 'SampleTime', num2str(Ts));
outR = addb(mdl, 'simulink/Sinks/Out1', 'request', [740 80 770 94]);
set_param(outR, 'OutDataTypeStr', 'fixdt(1,7,4)', 'SampleTime', num2str(Ts));
ln(mdl, cP, 1, outP, 1);
ln(mdl, cR, 1, outR, 1);
end

function h = addb(mdl, src, name, pos)
% add a block at mdl/name from library block src, at position pos
h = add_block(src, [mdl '/' name], 'Position', pos);
end

function ln(mdl, s, sp, d, dp)
% connect output port sp of block handle s to input port dp of block handle d
add_line(mdl, [get_param(s, 'Name') '/' num2str(sp)], ...
    [get_param(d, 'Name') '/' num2str(dp)], 'autorouting', 'off');
end
