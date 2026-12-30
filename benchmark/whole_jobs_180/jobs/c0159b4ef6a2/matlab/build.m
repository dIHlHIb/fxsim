function mdl = build()
% Builds the specimen-carousel indexer as a discrete Simulink model.
% State: pocket index held in a Unit Delay (initial pocket 4).
% Each tick: raw = pocket + travel; forward seam passage when raw >= 13,
% reverse seam passage when raw < 0; pocket = raw wrapped into 0..12.
mdl = 'specimen_carousel_index';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StartTime', '0', 'StopTime', '39.875');

ts = '0.125';
% root inport
add_block('simulink/Sources/In1', [mdl '/travel'], 'Port', '1', ...
    'OutDataTypeStr', 'fixdt(1,5,0)', 'SampleTime', ts, 'PortDimensions', '1', ...
    'Position', [30 60 60 74]);
% state
add_block('simulink/Discrete/Unit Delay', [mdl '/pocket_state'], ...
    'InitialCondition', '4', 'SampleTime', ts, 'Position', [150 150 190 180]);
% raw = pocket + travel
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/travel_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [100 60 140 80]);
add_block('simulink/Math Operations/Sum', [mdl '/raw_sum'], ...
    'Inputs', '++', 'Position', [230 100 260 130]);
% seam tests
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/fwd_seam'], ...
    'relop', '>=', 'const', '13', 'Position', [320 40 380 70]);
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/rev_seam'], ...
    'relop', '<', 'const', '0', 'Position', [320 180 380 210]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/fwd_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [420 40 460 70]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/rev_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [420 180 460 210]);
% wrap: pocket = raw - 13*fwd + 13*rev
add_block('simulink/Math Operations/Gain', [mdl '/wrap_fwd'], ...
    'Gain', '-13', 'Position', [500 40 530 70]);
add_block('simulink/Math Operations/Gain', [mdl '/wrap_rev'], ...
    'Gain', '13', 'Position', [500 180 530 210]);
add_block('simulink/Math Operations/Sum', [mdl '/pocket_sum'], ...
    'Inputs', '+++', 'Position', [340 100 370 150]);
% crossing = fwd - rev
add_block('simulink/Math Operations/Sum', [mdl '/cross_sum'], ...
    'Inputs', '+-', 'Position', [500 100 530 130]);
% output conversions
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/pocket_out_cvt'], ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'Position', [600 150 640 170]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/cross_out_cvt'], ...
    'OutDataTypeStr', 'fixdt(1,3,0)', 'Position', [600 100 640 130]);
% root outports
add_block('simulink/Sinks/Out1', [mdl '/pocket'], 'Port', '1', ...
    'SampleTime', ts, 'Position', [700 150 730 170]);
add_block('simulink/Sinks/Out1', [mdl '/crossing'], 'Port', '2', ...
    'SampleTime', ts, 'Position', [700 100 730 120]);

% wiring
add_line(mdl, 'travel/1', 'travel_dbl/1');
add_line(mdl, 'pocket_state/1', 'raw_sum/1');
add_line(mdl, 'travel_dbl/1', 'raw_sum/2');
add_line(mdl, 'raw_sum/1', 'fwd_seam/1');
add_line(mdl, 'raw_sum/1', 'rev_seam/1');
add_line(mdl, 'fwd_seam/1', 'fwd_dbl/1');
add_line(mdl, 'rev_seam/1', 'rev_dbl/1');
add_line(mdl, 'fwd_dbl/1', 'wrap_fwd/1');
add_line(mdl, 'rev_dbl/1', 'wrap_rev/1');
add_line(mdl, 'raw_sum/1', 'pocket_sum/1');
add_line(mdl, 'wrap_fwd/1', 'pocket_sum/2');
add_line(mdl, 'wrap_rev/1', 'pocket_sum/3');
add_line(mdl, 'fwd_dbl/1', 'cross_sum/1');
add_line(mdl, 'rev_dbl/1', 'cross_sum/2');
add_line(mdl, 'pocket_sum/1', 'pocket_state/1');
add_line(mdl, 'pocket_sum/1', 'pocket_out_cvt/1');
add_line(mdl, 'pocket_out_cvt/1', 'pocket/1');
add_line(mdl, 'cross_sum/1', 'cross_out_cvt/1');
add_line(mdl, 'cross_out_cvt/1', 'crossing/1');

