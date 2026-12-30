function mdl = build()
%BUILD  Construct the specimen carousel model in memory and return its name.
%   Fixed-step discrete model, period 0.125 s, no test stimulus.
%
%   State: pocket p (ufix5, initial 4). Each tick:
%     s   = travel + p                         (sfix8, exact, range -12..24)
%     neg = (s < 0),  big = (s >= 13)           (booleans -> 0/1)
%     pocket = s + 13*neg - 13*big              (= (p+travel) mod 13, ufix5)
%     crossing = big - neg                      (sfix3, -1..+1)

mdl = 'specimen_carousel';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125');

S8 = 'fixdt(1,8,0)';

% Root inport: travel
add_block('simulink/Sources/In1', [mdl '/travel'], ...
    'Position', [30 60 60 74], ...
    'PortDimensions', '1', 'SampleTime', '0.125', 'OutDataTypeStr', 'fixdt(1,5,0)');

% Pocket state (unit delay, initial pocket 4)
add_block('simulink/Discrete/Unit Delay', [mdl '/pdly'], ...
    'Position', [30 150 60 180], ...
    'InitialCondition', '4', 'SampleTime', '0.125');

% s = travel + pocket
add_block('simulink/Math Operations/Sum', [mdl '/s'], ...
    'Position', [120 70 150 110], ...
    'Inputs', '++', 'OutDataTypeStr', S8, 'AccumDataTypeStr', S8);

% constants for the comparisons
add_block('simulink/Sources/Constant', [mdl '/k0'], ...
    'Position', [120 180 150 200], ...
    'Value', '0', 'OutDataTypeStr', S8);
add_block('simulink/Sources/Constant', [mdl '/k13'], ...
    'Position', [120 220 150 240], ...
    'Value', '13', 'OutDataTypeStr', S8);

% neg = (s < 0), big = (s >= 13)
add_block('simulink/Logic and Bit Operations/Relational Operator', [mdl '/rNeg'], ...
    'Position', [200 40 240 60], 'Operator', '<');
add_block('simulink/Logic and Bit Operations/Relational Operator', [mdl '/rBig'], ...
    'Position', [200 100 240 120], 'Operator', '>=');

% booleans -> 0/1 stored integers
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/cNeg'], ...
    'Position', [280 40 320 60], ...
    'OutDataTypeStr', S8, 'RndMeth', 'Zero', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/cBig'], ...
    'Position', [280 100 320 120], ...
    'OutDataTypeStr', S8, 'RndMeth', 'Zero', 'SaturateOnIntegerOverflow', 'off');

% 13*neg and 13*big
add_block('simulink/Math Operations/Gain', [mdl '/gNeg'], ...
    'Position', [360 40 390 60], ...
    'Gain', '13', 'OutDataTypeStr', S8, 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [mdl '/gBig'], ...
    'Position', [360 100 390 120], ...
    'Gain', '13', 'OutDataTypeStr', S8, 'SaturateOnIntegerOverflow', 'off');

% pre-wrap value: s + 13*neg - 13*big
add_block('simulink/Math Operations/Sum', [mdl '/n'], ...
    'Position', [440 70 470 110], ...
    'Inputs', '++-', 'OutDataTypeStr', S8, 'AccumDataTypeStr', S8);

% pocket output, ufix5
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/pc'], ...
    'Position', [510 80 550 100], ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'RndMeth', 'Zero', 'SaturateOnIntegerOverflow', 'on');

% crossing = big - neg
add_block('simulink/Math Operations/Sum', [mdl '/cr'], ...
    'Position', [510 140 540 180], ...
    'Inputs', '+-', 'OutDataTypeStr', 'fixdt(1,3,0)', 'AccumDataTypeStr', S8);

% root outports
add_block('simulink/Sinks/Out1', [mdl '/pocket'], ...
    'Position', [600 80 630 100], ...
    'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(0,5,0)');
add_block('simulink/Sinks/Out1', [mdl '/crossing'], ...
    'Position', [600 140 630 160], ...
    'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(1,3,0)');

% wiring
add_line(mdl, 'travel/1', 's/1', 'autorouting', 'on');
add_line(mdl, 'pdly/1',   's/2', 'autorouting', 'on');
add_line(mdl, 's/1',      'rNeg/1', 'autorouting', 'on');
add_line(mdl, 'k0/1',     'rNeg/2', 'autorouting', 'on');
add_line(mdl, 's/1',      'rBig/1', 'autorouting', 'on');
add_line(mdl, 'k13/1',    'rBig/2', 'autorouting', 'on');
add_line(mdl, 'rNeg/1',   'cNeg/1', 'autorouting', 'on');
add_line(mdl, 'rBig/1',   'cBig/1', 'autorouting', 'on');
add_line(mdl, 'cNeg/1',   'gNeg/1', 'autorouting', 'on');
add_line(mdl, 'cBig/1',   'gBig/1', 'autorouting', 'on');
add_line(mdl, 's/1',      'n/1', 'autorouting', 'on');
add_line(mdl, 'gNeg/1',   'n/2', 'autorouting', 'on');
add_line(mdl, 'gBig/1',   'n/3', 'autorouting', 'on');
add_line(mdl, 'n/1',      'pc/1', 'autorouting', 'on');
add_line(mdl, 'pc/1',     'pdly/1', 'autorouting', 'on');
add_line(mdl, 'pc/1',     'pocket/1', 'autorouting', 'on');
add_line(mdl, 'cBig/1',   'cr/1', 'autorouting', 'on');
add_line(mdl, 'cNeg/1',   'cr/2', 'autorouting', 'on');
add_line(mdl, 'cr/1',     'crossing/1', 'autorouting', 'on');
end
