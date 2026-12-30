function name = build()
% BUILD  Creates the telescope guide-correction damper model in memory.
%   Discrete, fixed step Ts = 1/32 s. Trim[k] = clamp(round_1/16(0.75*Trim[k-1]
%   + 0.625*(Demand[k]-Measured[k])), -3.125, 3.125), with Trim[-1] = -0.25.
%   Every intermediate value is an exact dyadic rational held in double, so the
%   only quantizations are the single convergent (ties-to-even) rounding to
%   1/16 V and the rail clamp. Returns the name of the loaded model.

Ts = 0.03125;
name = 'telescope_guide_damper';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
load_system(name);

set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts), 'StartTime', '0', 'StopTime', '10');

% Root inports (order: Demand, Measured)
add_block('simulink/Sources/In1', [name '/Demand'], 'Position', [20 40 50 54]);
set_param([name '/Demand'], 'OutDataTypeStr', 'fixdt(1,10,5)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));
add_block('simulink/Sources/In1', [name '/Measured'], 'Position', [20 120 50 134]);
set_param([name '/Measured'], 'OutDataTypeStr', 'fixdt(1,10,5)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));

% Pointing error (double, exact)
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/ToDblD'], ...
    'Position', [80 40 120 54], 'OutDataTypeStr', 'double');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/ToDblM'], ...
    'Position', [80 120 120 134], 'OutDataTypeStr', 'double');
add_block('simulink/Math Operations/Sum', [name '/Error'], ...
    'Position', [150 80 170 110], 'Inputs', '+-');
add_block('simulink/Math Operations/Gain', [name '/GainErr'], ...
    'Position', [200 80 240 110], 'Gain', '0.625');

% Previous applied trim (double copy of stored Trim)
add_block('simulink/Discrete/Unit Delay', [name '/PrevTrim'], ...
    'Position', [200 190 240 220], 'InitialCondition', '-0.25', ...
    'SampleTime', num2str(Ts));
add_block('simulink/Math Operations/Gain', [name '/GainPrev'], ...
    'Position', [270 190 310 220], 'Gain', '0.75');

add_block('simulink/Math Operations/Sum', [name '/Combine'], ...
    'Position', [340 100 360 140], 'Inputs', '++');

% Round once to 1/16 V (ties to even); wide enough not to overflow
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/RoundTrim'], ...
    'Position', [390 110 430 130], 'OutDataTypeStr', 'fixdt(1,16,4)', ...
    'RndMeth', 'Convergent', 'SaturateOnIntegerOverflow', 'on');
% Limit to +-3.125 V
add_block('simulink/Discontinuities/Saturation', [name '/Limit'], ...
    'Position', [460 110 500 130], 'UpperLimit', '3.125', 'LowerLimit', '-3.125');
% Stored Trim type fixdt(1,9,4) (exact: value already on the 1/16 grid)
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/ToTrim'], ...
    'Position', [530 110 570 130], 'OutDataTypeStr', 'fixdt(1,9,4)', ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sinks/Out1', [name '/Trim'], 'Position', [610 110 640 130]);
set_param([name '/Trim'], 'SampleTime', num2str(Ts));

% Feed the applied value back as double
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/ToDblTrim'], ...
    'Position', [530 190 570 210], 'OutDataTypeStr', 'double');

% Wiring
add_line(name, 'Demand/1', 'ToDblD/1');
add_line(name, 'Measured/1', 'ToDblM/1');
add_line(name, 'ToDblD/1', 'Error/1');
add_line(name, 'ToDblM/1', 'Error/2');
add_line(name, 'Error/1', 'GainErr/1');
add_line(name, 'GainErr/1', 'Combine/1');
add_line(name, 'PrevTrim/1', 'GainPrev/1');
add_line(name, 'GainPrev/1', 'Combine/2');
add_line(name, 'Combine/1', 'RoundTrim/1');
add_line(name, 'RoundTrim/1', 'Limit/1');
add_line(name, 'Limit/1', 'ToTrim/1');
add_line(name, 'ToTrim/1', 'Trim/1');
add_line(name, 'ToTrim/1', 'ToDblTrim/1');
add_line(name, 'ToDblTrim/1', 'PrevTrim/1');

set_param(name, 'ExternalInput', '');
end
