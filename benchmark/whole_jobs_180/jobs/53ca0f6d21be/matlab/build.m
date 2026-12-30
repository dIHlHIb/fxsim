function mdl = build()
% Tray dispatcher. Each tick the arrivals are added to the parts left in the
% tray being filled (initially 4). Every full tray of 11 is released on 'packed'
% (0 or 1, since the total is at most 9 + 10 = 19 < 22); the remainder is
% reported on 'loose' and kept as the state for the next tick.
mdl = 'trayDispatch';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'StopTime', '100');

% Root inport: arrivals fixdt(0,5,0), 0.5 s
add_block('simulink/Sources/In1', [mdl '/arrivals'], 'Position', [30 60 60 74]);
set_param([mdl '/arrivals'], 'Port', '1', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'PortDimensions', '1', 'SampleTime', '0.5');

% Parts kept toward the next fill, initial 4 parts (fixdt(0,5,0) from loose)
add_block('simulink/Discrete/Unit Delay', [mdl '/stateDelay'], 'Position', [30 130 60 160]);
set_param([mdl '/stateDelay'], 'InitialCondition', '4', 'SampleTime', '0.5');

% total = arrivals + state
add_block('simulink/Math Operations/Add', [mdl '/total'], 'Position', [120 80 150 115]);
set_param([mdl '/total'], 'Inputs', '++', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'SaturateOnIntegerOverflow', 'off');

% full tray flag: total >= 11
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/fullTray'], ...
    'Position', [200 40 240 70]);
set_param([mdl '/fullTray'], 'relop', '>=', 'const', '11');

% packed = trays released this tick, fixdt(0,3,0)
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/toPacked'], ...
    'Position', [280 40 320 70]);
set_param([mdl '/toPacked'], 'OutDataTypeStr', 'fixdt(0,3,0)');

% 11 * packed
add_block('simulink/Math Operations/Gain', [mdl '/trayParts'], 'Position', [340 100 380 130]);
set_param([mdl '/trayParts'], 'Gain', '11', 'ParamDataTypeStr', 'fixdt(0,4,0)', ...
    'OutDataTypeStr', 'fixdt(0,6,0)');

% residual = total - 11 * packed
add_block('simulink/Math Operations/Add', [mdl '/residual'], 'Position', [420 80 450 115]);
set_param([mdl '/residual'], 'Inputs', '+-', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'SaturateOnIntegerOverflow', 'off');

% loose as fixdt(0,5,0): output and state
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/toLoose'], ...
    'Position', [490 80 530 115]);
set_param([mdl '/toLoose'], 'OutDataTypeStr', 'fixdt(0,5,0)');

% root outports
add_block('simulink/Sinks/Out1', [mdl '/packed'], 'Position', [360 40 390 54]);
set_param([mdl '/packed'], 'Port', '1', 'OutDataTypeStr', 'fixdt(0,3,0)', ...
    'PortDimensions', '1', 'SampleTime', '0.5');
add_block('simulink/Sinks/Out1', [mdl '/loose'], 'Position', [580 80 610 94]);
set_param([mdl '/loose'], 'Port', '2', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'PortDimensions', '1', 'SampleTime', '0.5');

% wiring
add_line(mdl, 'arrivals/1', 'total/1');
add_line(mdl, 'stateDelay/1', 'total/2');
add_line(mdl, 'total/1', 'fullTray/1');
add_line(mdl, 'total/1', 'residual/1');
add_line(mdl, 'fullTray/1', 'toPacked/1');
add_line(mdl, 'toPacked/1', 'packed/1');
add_line(mdl, 'toPacked/1', 'trayParts/1');
add_line(mdl, 'trayParts/1', 'residual/2');
add_line(mdl, 'residual/1', 'toLoose/1');
add_line(mdl, 'toLoose/1', 'loose/1');
add_line(mdl, 'toLoose/1', 'stateDelay/1');
end
