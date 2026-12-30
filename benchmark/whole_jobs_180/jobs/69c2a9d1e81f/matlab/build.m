function name = build()
% Spindle impact envelope model, three lanes, fixdt(1,16,5) ports.
% Builds the model in memory (no files are written) and returns its name.
%
% Per lane, at tick n (exact real arithmetic, units of 1/32 mm/s internally
% exact in every stage):
%   new      = max(0, |v(n) - v(n-1)| - 0.375)
%   retained = floor32(0.75 * y(n-1))     (floor to a multiple of 1/32)
%   y(n)     = max(new, retained)
% with v(-1) = 0 and y(-1) = 0.
name = 'spindle_impact';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.015625');

Ts = '0.015625';
T16 = 'fixdt(1,16,5)';
T17 = 'fixdt(1,17,5)';
T18 = 'fixdt(1,18,5)';

% Root ports
addb(name, 'simulink/Sources/In1', 'vibration', [30 60 60 74]);
set_param([name '/vibration'], 'PortDimensions', '3', 'SampleTime', Ts, ...
    'OutDataTypeStr', T16);
addb(name, 'simulink/Sinks/Out1', 'impact', [900 60 930 74]);
set_param([name '/impact'], 'PortDimensions', '3', 'SampleTime', Ts, ...
    'OutDataTypeStr', T16);

% Previous velocity
addb(name, 'simulink/Discrete/Unit Delay', 'prevVib', [120 100 170 130]);
set_param([name '/prevVib'], 'InitialCondition', '0', 'SampleTime', Ts);

% Velocity change, exact in 17 bits
addb(name, 'simulink/Math Operations/Add', 'diffVib', [220 60 250 90]);
set_param([name '/diffVib'], 'Inputs', '+-', 'OutDataTypeStr', T17, ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

addb(name, 'simulink/Math Operations/Abs', 'absDiff', [290 60 320 90]);
set_param([name '/absDiff'], 'OutDataTypeStr', T17, ...
    'SaturateOnIntegerOverflow', 'off');

% Constant 0.375 and reduction
addb(name, 'simulink/Sources/Constant', 'c0375', [290 120 320 140]);
set_param([name '/c0375'], 'Value', '0.375', 'OutDataTypeStr', 'fixdt(1,8,5)', ...
    'SampleTime', Ts);

addb(name, 'simulink/Math Operations/Add', 'reduce', [360 60 390 100]);
set_param([name '/reduce'], 'Inputs', '+-', 'OutDataTypeStr', T18, ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

addb(name, 'simulink/Discontinuities/Saturation', 'floorZero', [430 60 460 100]);
set_param([name '/floorZero'], 'UpperLimit', '4000', 'LowerLimit', '0', ...
    'OutDataTypeStr', T18);

% Retained indication: previous output, times 0.75, floored to 1/32
addb(name, 'simulink/Discrete/Unit Delay', 'prevImpact', [520 170 570 200]);
set_param([name '/prevImpact'], 'InitialCondition', '0', 'SampleTime', Ts);

addb(name, 'simulink/Math Operations/Gain', 'retain75', [600 160 640 200]);
set_param([name '/retain75'], 'Gain', '0.75', 'ParamDataTypeStr', 'fixdt(1,8,4)', ...
    'OutDataTypeStr', T18, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% Larger of new and retained
addb(name, 'simulink/Math Operations/MinMax', 'pickBig', [680 80 720 130]);
set_param([name '/pickBig'], 'Function', 'max', 'Inputs', '2', ...
    'OutDataTypeStr', T18);

% Back to the port type
addb(name, 'simulink/Signal Attributes/Data Type Conversion', 'toOut', [770 90 810 120]);
set_param([name '/toOut'], 'OutDataTypeStr', T16, 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');

% Wiring
add_line(name, 'vibration/1', 'prevVib/1', 'autorouting', 'on');
add_line(name, 'vibration/1', 'diffVib/1', 'autorouting', 'on');
add_line(name, 'prevVib/1', 'diffVib/2', 'autorouting', 'on');
add_line(name, 'diffVib/1', 'absDiff/1', 'autorouting', 'on');
add_line(name, 'absDiff/1', 'reduce/1', 'autorouting', 'on');
add_line(name, 'c0375/1', 'reduce/2', 'autorouting', 'on');
add_line(name, 'reduce/1', 'floorZero/1', 'autorouting', 'on');
add_line(name, 'floorZero/1', 'pickBig/1', 'autorouting', 'on');
add_line(name, 'prevImpact/1', 'retain75/1', 'autorouting', 'on');
add_line(name, 'retain75/1', 'pickBig/2', 'autorouting', 'on');
add_line(name, 'pickBig/1', 'toOut/1', 'autorouting', 'on');
add_line(name, 'toOut/1', 'prevImpact/1', 'autorouting', 'on');
add_line(name, 'toOut/1', 'impact/1', 'autorouting', 'on');
end

function addb(sys, src, blockname, pos)
add_block(src, [sys '/' blockname], 'Position', pos);
end
