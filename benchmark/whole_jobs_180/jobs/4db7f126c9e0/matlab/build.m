function mdl = build()
%BUILD Builds the wind-speed report encoder and returns the loaded model name.
%   Word length W = 9 bits (5 integer, 4 fractional). Speed in m/s is
%   clip(pulseRate*13/8 - 1.5, 0, 30); the code is round-half-up(speed*2^4),
%   computed as clip(floor(26*pulseRate - 23.5), 0, 480), which is exact in
%   double precision. speedBits is the constant 9.

mdl = 'wind_speed_report';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'StopTime', '10');

% Root inport: pulse rate, ufix10 with 5 fractional bits, period 0.5 s
add_block('simulink/Sources/In1', [mdl '/pulseRate'], ...
    'Position', [30 60 60 74], 'OutDataTypeStr', 'fixdt(0,10,5)', ...
    'SampleTime', '0.5', 'PortDimensions', '1');

add_block('simulink/Commonly Used Blocks/Data Type Conversion', [mdl '/ToDouble'], ...
    'Position', [100 55 150 80], 'OutDataTypeStr', 'double');

add_block('simulink/Math Operations/Gain', [mdl '/ScaleBy26'], ...
    'Position', [180 55 230 80], 'Gain', '26');

add_block('simulink/Math Operations/Bias', [mdl '/RoundOffset'], ...
    'Position', [260 55 310 80], 'Bias', '-23.5');

add_block('simulink/Math Operations/Rounding Function', [mdl '/FloorRound'], ...
    'Position', [340 55 390 80], 'Operator', 'floor');

add_block('simulink/Discontinuities/Saturation', [mdl '/ClipCode'], ...
    'Position', [420 55 470 80], 'UpperLimit', '480', 'LowerLimit', '0');

add_block('simulink/Commonly Used Blocks/Data Type Conversion', [mdl '/ToCode'], ...
    'Position', [500 55 550 80], 'OutDataTypeStr', 'fixdt(0,13,0)');

add_block('simulink/Sinks/Out1', [mdl '/speedCode'], ...
    'Position', [600 60 630 74], 'SampleTime', '0.5');

add_block('simulink/Sources/Constant', [mdl '/WordLengthBits'], ...
    'Position', [100 140 150 170], 'Value', '9', ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.5');

add_block('simulink/Sinks/Out1', [mdl '/speedBits'], ...
    'Position', [600 140 630 154], 'SampleTime', '0.5');

add_line(mdl, 'pulseRate/1', 'ToDouble/1');
add_line(mdl, 'ToDouble/1', 'ScaleBy26/1');
add_line(mdl, 'ScaleBy26/1', 'RoundOffset/1');
add_line(mdl, 'RoundOffset/1', 'FloorRound/1');
add_line(mdl, 'FloorRound/1', 'ClipCode/1');
add_line(mdl, 'ClipCode/1', 'ToCode/1');
add_line(mdl, 'ToCode/1', 'speedCode/1');
add_line(mdl, 'WordLengthBits/1', 'speedBits/1');

end
