function mdl = build()
%BUILD  Reflector tilt rate-limited tracker, discrete, Ts = 1/32 s.
%   Each tick: reachable window is [prev-0.625, prev+0.375] (prev = last
%   issued Angle, initially 0). Angle = Demand clamped into that window.
%   All internal arithmetic is exact fixed-point in 1/8-degree units with
%   12-bit words, so no intermediate wraps; the output is cast to
%   fixdt(1,9,3), which is exact because the clamped value always lies in
%   the representable range.

mdl = 'solar_tilt_ctrl';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

Ts  = '0.03125';
TIO = 'fixdt(1,9,3)';
TW  = 'fixdt(1,12,3)';

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', 'inf');
set_param(mdl, 'SaveOutput', 'on');

% ---- root ports -------------------------------------------------------
inD = [mdl '/Demand'];
add_block('simulink/Sources/In1', inD, 'Position', [30 60 60 74]);
set_param(inD, 'OutDataTypeStr', TIO, 'SampleTime', Ts, 'PortDimensions', '1');

outA = [mdl '/Angle'];
add_block('simulink/Sinks/Out1', outA, 'Position', [900 60 930 74]);
set_param(outA, 'SampleTime', Ts, 'OutDataTypeStr', TIO);

% ---- state: last issued Angle --------------------------------------------
ud = [mdl '/PrevAngle'];
add_block('simulink/Discrete/Unit Delay', ud, 'Position', [120 200 160 230]);
set_param(ud, 'InitialCondition', '0', 'SampleTime', Ts);

% ---- window bounds (1/8-degree exact, 12-bit words) -----------------------
cUp = [mdl '/Up_0p375'];
add_block('simulink/Sources/Constant', cUp, 'Position', [120 280 160 300]);
set_param(cUp, 'Value', '0.375', 'OutDataTypeStr', 'fixdt(1,6,3)', ...
    'SampleTime', Ts);

cDn = [mdl '/Down_0p625'];
add_block('simulink/Sources/Constant', cDn, 'Position', [120 330 160 350]);
set_param(cDn, 'Value', '0.625', 'OutDataTypeStr', 'fixdt(1,6,3)', ...
    'SampleTime', Ts);

hiS = [mdl '/Hi_Sum'];
add_block('simulink/Math Operations/Add', hiS, 'Position', [220 200 260 240]);
set_param(hiS, 'Inputs', '++', 'OutDataTypeStr', TW);

loS = [mdl '/Lo_Sum'];
add_block('simulink/Math Operations/Subtract', loS, 'Position', [220 300 260 340]);
set_param(loS, 'OutDataTypeStr', TW);

% ---- demand and clamp into window: out = min(hi, max(lo, D)) ----------
cvD = [mdl '/Demand_to_W'];
add_block('simulink/Signal Attributes/Data Type Conversion', cvD, ...
    'Position', [100 60 140 90]);
set_param(cvD, 'OutDataTypeStr', TW);

mxLo = [mdl '/Max_Lo'];
add_block('simulink/Math Operations/MinMax', mxLo, 'Position', [330 80 370 120]);
set_param(mxLo, 'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', TW);

mnHi = [mdl '/Min_Hi'];
add_block('simulink/Math Operations/MinMax', mnHi, 'Position', [440 110 480 150]);
set_param(mnHi, 'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', TW);

cvA = [mdl '/Angle_cast'];
add_block('simulink/Signal Attributes/Data Type Conversion', cvA, ...
    'Position', [560 110 600 140]);
set_param(cvA, 'OutDataTypeStr', TIO);

% ---- wiring -------------------------------------------------------------
add_line(mdl, 'Demand/1', 'Demand_to_W/1');
add_line(mdl, 'PrevAngle/1', 'Hi_Sum/1');
add_line(mdl, 'Up_0p375/1', 'Hi_Sum/2');
add_line(mdl, 'PrevAngle/1', 'Lo_Sum/1');
add_line(mdl, 'Down_0p625/1', 'Lo_Sum/2');
add_line(mdl, 'Lo_Sum/1', 'Max_Lo/2');
add_line(mdl, 'Demand_to_W/1', 'Max_Lo/1');
add_line(mdl, 'Max_Lo/1', 'Min_Hi/1');
add_line(mdl, 'Hi_Sum/1', 'Min_Hi/2');
add_line(mdl, 'Min_Hi/1', 'Angle_cast/1');
add_line(mdl, 'Angle_cast/1', 'Angle/1');
add_line(mdl, 'Angle_cast/1', 'PrevAngle/1');
end
