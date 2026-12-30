function mdl = build()
%BUILD  Foil strip registration counter (discrete, fixed step 0.125 s).
%   State s (ufix6, init 9) = perforations credited to the next blank.
%   Each tick: t = s + Feed (signed 9-bit, max 67 fits);
%   if t >= 37: Cut = 1, Offset = t - 37; else Cut = 0, Offset = t.
%   Offset feeds back to the state through a Unit Delay.
%   Returns the name of the loaded, in-memory model (no files are written).

mdl = 'foil_registration';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl, 'Model');
open_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StopTime', '10');

T = '0.125';
sig = 'fixdt(1,9,0)';   % signed working word: range -256..255 covers 0..67 and -37..30

% Root ports
add_block('simulink/Sources/In1', [mdl '/Feed'], 'Position', [30 80 60 94]);
set_param([mdl '/Feed'], 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', T, ...
    'PortDimensions', '1');

add_block('simulink/Sinks/Out1', [mdl '/Offset'], 'Position', [900 60 930 74]);
set_param([mdl '/Offset'], 'OutDataTypeStr', 'fixdt(0,6,0)', 'SampleTime', T, 'PortDimensions', '1');
add_block('simulink/Sinks/Out1', [mdl '/Cut'], 'Position', [900 200 930 214]);
set_param([mdl '/Cut'], 'OutDataTypeStr', 'fixdt(0,2,0)', 'SampleTime', T, 'PortDimensions', '1');

% State: Offset fed back through a unit delay, initial 9 perforations
add_block('simulink/Discrete/Unit Delay', [mdl '/Delay'], 'Position', [520 130 560 160]);
set_param([mdl '/Delay'], 'InitialCondition', '9', 'SampleTime', T);

% Feed and state converted to signed working words
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/FeedCast'], ...
    'Position', [110 80 150 110]);
set_param([mdl '/FeedCast'], 'OutDataTypeStr', sig);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/StateCast'], ...
    'Position', [110 130 150 160]);
set_param([mdl '/StateCast'], 'OutDataTypeStr', sig);

% t = s + feed
add_block('simulink/Math Operations/Add', [mdl '/Add'], 'Position', [220 90 250 130]);
set_param([mdl '/Add'], 'Inputs', '++', 'OutDataTypeStr', sig);

% threshold constant 37
add_block('simulink/Sources/Constant', [mdl '/Thr'], 'Position', [220 190 260 210]);
set_param([mdl '/Thr'], 'Value', '37', 'OutDataTypeStr', sig);

% cut = (t >= 37)
add_block('simulink/Logic and Bit Operations/Relational Operator', [mdl '/Ge'], ...
    'Position', [320 180 360 210]);
set_param([mdl '/Ge'], 'Operator', '>=');

% t - 37
add_block('simulink/Math Operations/Add', [mdl '/Sub'], 'Position', [320 40 350 80]);
set_param([mdl '/Sub'], 'Inputs', '+-', 'OutDataTypeStr', sig);

% select wrapped or unwrapped value
add_block('simulink/Signal Routing/Switch', [mdl '/Sel'], 'Position', [420 80 450 130]);
set_param([mdl '/Sel'], 'Criteria', 'u2 >= Threshold', 'Threshold', '0.5', ...
    'OutDataTypeStr', sig);

% Offset: unsigned 6-bit (0..36)
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/OffCast'], ...
    'Position', [620 80 660 110]);
set_param([mdl '/OffCast'], 'OutDataTypeStr', 'fixdt(0,6,0)');

% Cut: unsigned 2-bit (0 or 1)
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/CutCast'], ...
    'Position', [420 200 460 230]);
set_param([mdl '/CutCast'], 'OutDataTypeStr', 'fixdt(0,2,0)');

% Wiring
add_line(mdl, 'Feed/1', 'FeedCast/1');
add_line(mdl, 'Delay/1', 'StateCast/1');
add_line(mdl, 'FeedCast/1', 'Add/1');
add_line(mdl, 'StateCast/1', 'Add/2');
add_line(mdl, 'Add/1', 'Ge/1');
add_line(mdl, 'Thr/1', 'Ge/2');
add_line(mdl, 'Add/1', 'Sub/1');
add_line(mdl, 'Thr/1', 'Sub/2');
add_line(mdl, 'Sub/1', 'Sel/1');
add_line(mdl, 'Ge/1', 'Sel/2');
add_line(mdl, 'Add/1', 'Sel/3');
add_line(mdl, 'Sel/1', 'OffCast/1');
add_line(mdl, 'OffCast/1', 'Offset/1');
add_line(mdl, 'OffCast/1', 'Delay/1');
add_line(mdl, 'Ge/1', 'CutCast/1');
add_line(mdl, 'CutCast/1', 'Cut/1');

Simulink.BlockDiagram.arrangeSystem(mdl);
end
