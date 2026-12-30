function mdl = build()
%BUILD  Spring-gauge readout: LoadN = clip(F(Pickup-80.25), -12, 24),
%   rounded to the nearest 1/16 N and emitted as fixdt(1,10,4).
%   F(d) = (3/16)d for d<0, (5/32)d for d>=0, written as
%   F = (3/16)d - (1/32)*max(d,0) so that every operation is a linear
%   or piecewise-linear step on exact dyadic values.
%   Discrete, combinational (no state, no latency), period 1/32 s.

mdl = 'spring_gauge_readout';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
Ts = 0.03125;

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts), 'StopTime', num2str(2048*Ts - Ts));

% Root input: unsigned 11-bit, 3 fractional bits, scalar, 1/32 s
inP = [mdl '/Pickup'];
add_block('simulink/Sources/In1', inP, 'Position', [30 60 60 74]);
set_param(inP, 'OutDataTypeStr', 'fixdt(0,11,3)', 'PortDimensions', '1', ...
    'SampleTime', num2str(Ts));

% Exact conversion of the input to double (value is exact)
cIn = [mdl '/ToDouble'];
add_block('simulink/Signal Attributes/Data Type Conversion', cIn, ...
    'Position', [100 55 150 79]);
set_param(cIn, 'OutDataTypeStr', 'double');

% d = Pickup - 80.25
bias = [mdl '/Displacement'];
add_block('simulink/Math Operations/Bias', bias, 'Position', [190 55 240 79]);
set_param(bias, 'Bias', '-80.25');

% dNeg branch: (3/16) d
gNeg = [mdl '/Slope_Neg'];
add_block('simulink/Math Operations/Gain', gNeg, 'Position', [280 20 330 44]);
set_param(gNeg, 'Gain', '3/16');

% max(d,0) via saturation with lower limit 0
posPart = [mdl '/PosPart'];
add_block('simulink/Discontinuities/Saturation', posPart, 'Position', [280 90 330 114]);
set_param(posPart, 'UpperLimit', 'inf', 'LowerLimit', '0');

% -(1/32) * max(d,0)
gPos = [mdl '/Slope_Corr'];
add_block('simulink/Math Operations/Gain', gPos, 'Position', [370 90 420 114]);
set_param(gPos, 'Gain', '-1/32');

% F = (3/16)d - (1/32)max(d,0)
sumF = [mdl '/Force'];
add_block('simulink/Math Operations/Sum', sumF, 'Position', [460 50 490 90]);
set_param(sumF, 'Inputs', '++');

% Clip to [-12, 24] N
clipF = [mdl '/Clip'];
add_block('simulink/Discontinuities/Saturation', clipF, 'Position', [530 55 580 85]);
set_param(clipF, 'UpperLimit', '24', 'LowerLimit', '-12');

% Round to nearest 1/16 N (exactly the 6 integer + 4 fraction bit grid) -> fixdt(1,10,4)
cOut = [mdl '/ToLoadN'];
add_block('simulink/Signal Attributes/Data Type Conversion', cOut, ...
    'Position', [620 55 670 85]);
set_param(cOut, 'OutDataTypeStr', 'fixdt(1,10,4)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');

outY = [mdl '/LoadN'];
add_block('simulink/Sinks/Out1', outY, 'Position', [720 60 750 74]);
set_param(outY, 'OutDataTypeStr', 'fixdt(1,10,4)', 'PortDimensions', '1', ...
    'SampleTime', num2str(Ts));

% Wiring
add_line(mdl, 'Pickup/1', 'ToDouble/1');
add_line(mdl, 'ToDouble/1', 'Displacement/1');
add_line(mdl, 'Displacement/1', 'Slope_Neg/1');
add_line(mdl, 'Displacement/1', 'PosPart/1');
add_line(mdl, 'PosPart/1', 'Slope_Corr/1');
add_line(mdl, 'Slope_Neg/1', 'Force/1');
add_line(mdl, 'Slope_Corr/1', 'Force/2');
add_line(mdl, 'Force/1', 'Clip/1');
add_line(mdl, 'Clip/1', 'ToLoadN/1');
add_line(mdl, 'ToLoadN/1', 'LoadN/1');

end
