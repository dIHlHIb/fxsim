function mdl = build()
%BUILD  Heave/twist separator for two displacement pickups.
%   Returns the name of a loaded Simulink model (fixed-step discrete, Ts = 1/32 s).
%
%   Record: Level field fixdt(1,9,5)  (4 integer bits, LevelBits = 9)
%           Kick  field fixdt(1,11,6) (5 integer bits, KickBits  = 11)
%   Cost 9 + 11 = 20.  Worst-case rounding error is 1/64 + 1/128 = 3/128 mm.
%   Targets:  Level = (L[k]+L[k-1]+R[k]+R[k-1])/4,
%             Kick  = ((L[k]-R[k]) - (L[k-1]-R[k-1]))/2.
%   Rounding: q = floor(x*2^F + 1/2)/2^F (nearest, ties toward +inf), then saturate.

Ts  = 0.03125;
mdl = 'design';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts), 'StopTime', '10');

% ---- root inports -------------------------------------------------------
inL = addb(mdl, 'simulink/Sources/In1', 'Left', 1, 1);
set_param(inL, 'OutDataTypeStr', 'fixdt(1,13,8)', 'PortDimensions', '1', 'SampleTime', num2str(Ts));
inR = addb(mdl, 'simulink/Sources/In1', 'Right', 2, 1);
set_param(inR, 'OutDataTypeStr', 'fixdt(1,13,8)', 'PortDimensions', '1', 'SampleTime', num2str(Ts));

% ---- promote inputs to double (exact: all values are dyadic and small) ---
dL = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'ToDblL', 1, 2);
set_param(dL, 'OutDataTypeStr', 'double');
dR = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'ToDblR', 2, 2);
set_param(dR, 'OutDataTypeStr', 'double');
conn(mdl, 'Left/1', 'ToDblL/1');
conn(mdl, 'Right/1', 'ToDblR/1');

% ---- history --------------------------------------------------------------
udL = addb(mdl, 'simulink/Discrete/Unit Delay', 'PrevLeft', 1, 3);
udR = addb(mdl, 'simulink/Discrete/Unit Delay', 'PrevRight', 2, 3);
set_param(udL, 'InitialCondition', '0', 'SampleTime', num2str(Ts));
set_param(udR, 'InitialCondition', '0', 'SampleTime', num2str(Ts));
conn(mdl, 'ToDblL/1', 'PrevLeft/1');
conn(mdl, 'ToDblR/1', 'PrevRight/1');

% ---- heave: Level = (L + Lp + R + Rp)/4 --------------------------------
sLev = addb(mdl, 'simulink/Math Operations/Sum', 'SumLevel', 1, 4);
set_param(sLev, 'Inputs', '++++', 'IconShape', 'rectangular');
gLev = addb(mdl, 'simulink/Math Operations/Gain', 'LevelMean', 2, 4);
set_param(gLev, 'Gain', '0.25');
conn(mdl, 'ToDblL/1', 'SumLevel/1');
conn(mdl, 'PrevLeft/1', 'SumLevel/2');
conn(mdl, 'ToDblR/1', 'SumLevel/3');
conn(mdl, 'PrevRight/1', 'SumLevel/4');
conn(mdl, 'SumLevel/1', 'LevelMean/1');

% ---- differential: D = L - R, Kick = (D - Dp)/2 ----------------------------
sD = addb(mdl, 'simulink/Math Operations/Sum', 'SumDiff', 1, 5);
set_param(sD, 'Inputs', '+-', 'IconShape', 'rectangular');
conn(mdl, 'ToDblL/1', 'SumDiff/1');
conn(mdl, 'ToDblR/1', 'SumDiff/2');
udD = addb(mdl, 'simulink/Discrete/Unit Delay', 'PrevDiff', 2, 5);
set_param(udD, 'InitialCondition', '0', 'SampleTime', num2str(Ts));
conn(mdl, 'SumDiff/1', 'PrevDiff/1');
sK = addb(mdl, 'simulink/Math Operations/Sum', 'SumKickDelta', 3, 5);
set_param(sK, 'Inputs', '+-', 'IconShape', 'rectangular');
conn(mdl, 'SumDiff/1', 'SumKickDelta/1');
conn(mdl, 'PrevDiff/1', 'SumKickDelta/2');
gKick = addb(mdl, 'simulink/Math Operations/Gain', 'KickHalf', 4, 5);
set_param(gKick, 'Gain', '0.5');
conn(mdl, 'SumKickDelta/1', 'KickHalf/1');

% ---- Level record field: round(x*2^5) (nearest, ties up), saturate, widen -
gLq = addb(mdl, 'simulink/Math Operations/Gain', 'LevelScale', 1, 6);
set_param(gLq, 'Gain', '32');
bLq = addb(mdl, 'simulink/Math Operations/Bias', 'LevelHalf', 2, 6);
set_param(bLq, 'Bias', '0.5');
rLq = addb(mdl, 'simulink/Math Operations/Rounding Function', 'LevelFloor', 3, 6);
set_param(rLq, 'Operator', 'floor');
gLqi = addb(mdl, 'simulink/Math Operations/Gain', 'LevelUnscale', 4, 6);
set_param(gLq, 'Gain', '32');
set_param(gLqi, 'Gain', '1/32');
conn(mdl, 'LevelMean/1', 'LevelScale/1');
conn(mdl, 'LevelScale/1', 'LevelHalf/1');
conn(mdl, 'LevelHalf/1', 'LevelFloor/1');
conn(mdl, 'LevelFloor/1', 'LevelUnscale/1');
fLev = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'LevelField', 5, 6);
set_param(fLev, 'OutDataTypeStr', 'fixdt(1,9,5)', 'SaturateOnIntegerOverflow', 'on');
conn(mdl, 'LevelUnscale/1', 'LevelField/1');
wLev = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'LevelWiden', 6, 6);
set_param(wLev, 'OutDataTypeStr', 'fixdt(1,16,10)', 'SaturateOnIntegerOverflow', 'on');
conn(mdl, 'LevelField/1', 'LevelWiden/1');

% ---- Kick record field: round(x*2^6) (nearest, ties up), saturate, widen --
gKq = addb(mdl, 'simulink/Math Operations/Gain', 'KickScale', 1, 7);
set_param(gKq, 'Gain', '64');
bKq = addb(mdl, 'simulink/Math Operations/Bias', 'KickHalf2', 2, 7);
set_param(bKq, 'Bias', '0.5');
rKq = addb(mdl, 'simulink/Math Operations/Rounding Function', 'KickFloor', 3, 7);
set_param(rKq, 'Operator', 'floor');
gKqi = addb(mdl, 'simulink/Math Operations/Gain', 'KickUnscale', 4, 7);
set_param(gKqi, 'Gain', '1/64');
conn(mdl, 'KickHalf/1', 'KickScale/1');
conn(mdl, 'KickScale/1', 'KickHalf2/1');
conn(mdl, 'KickHalf2/1', 'KickFloor/1');
conn(mdl, 'KickFloor/1', 'KickUnscale/1');
fKick = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'KickField', 5, 7);
set_param(fKick, 'OutDataTypeStr', 'fixdt(1,11,6)', 'SaturateOnIntegerOverflow', 'on');
conn(mdl, 'KickUnscale/1', 'KickField/1');
wKick = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'KickWiden', 6, 7);
set_param(wKick, 'OutDataTypeStr', 'fixdt(1,16,10)', 'SaturateOnIntegerOverflow', 'on');
conn(mdl, 'KickField/1', 'KickWiden/1');

% ---- width indicators (constants) ----------------------------------------
cLB = addb(mdl, 'simulink/Sources/Constant', 'LevelBitsConst', 1, 8);
set_param(cLB, 'Value', '9', 'OutDataTypeStr', 'fixdt(0,6,1)', 'SampleTime', num2str(Ts));
cKB = addb(mdl, 'simulink/Sources/Constant', 'KickBitsConst', 2, 8);
set_param(cKB, 'Value', '11', 'OutDataTypeStr', 'fixdt(0,6,1)', 'SampleTime', num2str(Ts));

% ---- root outports ----------------------------------------------------------
outs = {'Level', 1, 'LevelWiden', 'fixdt(1,16,10)'; ...
        'Kick', 2, 'KickWiden', 'fixdt(1,16,10)'; ...
        'LevelBits', 3, 'LevelBitsConst', 'fixdt(0,6,1)'; ...
        'KickBits', 4, 'KickBitsConst', 'fixdt(0,6,1)'};
for i = 1:size(outs, 1)
    o = addb(mdl, 'simulink/Sinks/Out1', outs{i,1}, i, 9);
    set_param(o, 'Port', num2str(outs{i,2}), 'SampleTime', num2str(Ts));
    conn(mdl, [outs{i,3} '/1'], [outs{i,1} '/1']);
end

% Enforce declared output types on root outports.
for i = 1:size(outs, 1)
    try
        set_param([mdl '/' outs{i,1}], 'OutDataTypeStr', outs{i,4});
    catch
    end
end

set_param(mdl, 'Dirty', 'off');
end

function b = addb(mdl, src, name, row, col)
%ADDB  Add a block named NAME, placed on a simple grid.
b = [mdl '/' name];
pos = [60 + 150*(col-1), 40 + 70*(row-1), 110 + 150*(col-1), 70 + 70*(row-1)];
add_block(src, b, 'Position', pos, 'MakeNameUnique', 'off');
end

function conn(mdl, from, to)
add_line(mdl, from, to, 'autorouting', 'on');
end
