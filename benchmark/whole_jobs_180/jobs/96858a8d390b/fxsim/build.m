function name = build()
% Winch tension telemetry: builds the model and returns its name. No test stimulus is included.
%
% Arithmetic (all exact until the final encoding):
%   loadCell  u   : fixdt(1,13,6), stored integer code = value * 64
%   p, h          : the same signal delayed by 1 and 3 samples (zero before tick 0)
%   meanLoad      : (x + 2p + h)/4 -> Sum fixdt(1,16,6) -> Gain 1/4 (exact) -> fixdt(1,16,8)
%                   -> Convergent rounding to fixdt(1,8,4)  (W = 8, I = 4, scale 1/16)
%                   -> fixdt(1,18,10) root output
%   swing         : (x - h)/2  -> Sum fixdt(1,16,6) -> Gain 1/2 (exact) -> fixdt(1,16,7)
%                   -> Convergent rounding to fixdt(1,7,3)  (W = 7, I = 4, scale 1/8)
%                   -> fixdt(1,18,10) root output
%   meanLoadBits = 8, swingBits = 7 (fixdt(0,7,1)).
%   Payload = 2*8 + 7 = 23 bits per tick (<= 25).
% Rounding error bounds: meanLoad <= 1/32 kN (32/1024), swing <= 1/16 kN (64/1024).

name = 'winch_tension';
T = '0.0625';

if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', T);

% Root inports
add_block('simulink/Sources/In1', [name '/loadCell'], ...
    'Port', '1', 'OutDataTypeStr', 'fixdt(1,13,6)', 'PortDimensions', '1', ...
    'SampleTime', T, 'Interpolate', 'off');

% History: p = one sample earlier, h = three samples earlier; zero initial conditions
add_block('simulink/Discrete/Unit Delay', [name '/d1'], 'InitialCondition', '0', 'SampleTime', T);
add_block('simulink/Discrete/Unit Delay', [name '/d2'], 'InitialCondition', '0', 'SampleTime', T);
add_block('simulink/Discrete/Unit Delay', [name '/d3'], 'InitialCondition', '0', 'SampleTime', T);

% meanLoad path
add_block('simulink/Math Operations/Sum', [name '/S'], 'Inputs', '++++', ...
    'AccumDataTypeStr', 'fixdt(1,16,6)', 'OutDataTypeStr', 'fixdt(1,16,6)');
add_block('simulink/Math Operations/Gain', [name '/mT'], 'Gain', '0.25', ...
    'ParamDataTypeStr', 'fixdt(1,16,15)', 'OutDataTypeStr', 'fixdt(1,16,8)', 'RndMeth', 'Nearest');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/mC'], ...
    'OutDataTypeStr', 'fixdt(1,8,4)', 'RndMeth', 'Convergent', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/mOut'], ...
    'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% swing path
add_block('simulink/Math Operations/Sum', [name '/D'], 'Inputs', '+-', ...
    'AccumDataTypeStr', 'fixdt(1,16,6)', 'OutDataTypeStr', 'fixdt(1,16,6)');
add_block('simulink/Math Operations/Gain', [name '/sT'], 'Gain', '0.5', ...
    'ParamDataTypeStr', 'fixdt(1,16,15)', 'OutDataTypeStr', 'fixdt(1,16,7)', 'RndMeth', 'Nearest');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/sC'], ...
    'OutDataTypeStr', 'fixdt(1,7,3)', 'RndMeth', 'Convergent', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/sOut'], ...
    'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% Bit-width report constants (driven by constants only, so the period is set explicitly)
add_block('simulink/Sources/Constant', [name '/mBits'], 'Value', '8', ...
    'OutDataTypeStr', 'fixdt(0,7,1)', 'SampleTime', T);
add_block('simulink/Sources/Constant', [name '/sBits'], 'Value', '7', ...
    'OutDataTypeStr', 'fixdt(0,7,1)', 'SampleTime', T);

% Root outports, in port order
add_block('simulink/Sinks/Out1', [name '/meanLoad'], 'Port', '1');
add_block('simulink/Sinks/Out1', [name '/swing'], 'Port', '2');
add_block('simulink/Sinks/Out1', [name '/meanLoadBits'], 'Port', '3');
add_block('simulink/Sinks/Out1', [name '/swingBits'], 'Port', '4');

% Wiring
add_line(name, 'loadCell/1', 'd1/1');
add_line(name, 'd1/1', 'd2/1');
add_line(name, 'd2/1', 'd3/1');

add_line(name, 'loadCell/1', 'S/1');
add_line(name, 'd1/1', 'S/2');
add_line(name, 'd1/1', 'S/3');
add_line(name, 'd3/1', 'S/4');
add_line(name, 'S/1', 'mT/1');
add_line(name, 'mT/1', 'mC/1');
add_line(name, 'mC/1', 'mOut/1');

add_line(name, 'loadCell/1', 'D/1');
add_line(name, 'd3/1', 'D/2');
add_line(name, 'D/1', 'sT/1');
add_line(name, 'sT/1', 'sC/1');
add_line(name, 'sC/1', 'sOut/1');

add_line(name, 'mOut/1', 'meanLoad/1');
add_line(name, 'sOut/1', 'swing/1');
add_line(name, 'mBits/1', 'meanLoadBits/1');
add_line(name, 'sBits/1', 'swingBits/1');
end
