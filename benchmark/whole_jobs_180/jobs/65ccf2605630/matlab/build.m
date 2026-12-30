function name = build()
% Three-zone cold store fusion (floor, shelf, ceiling).
% Per lane: keep live if live in [-40,90] C and |live-backup| <= 1.5 C,
% otherwise substitute backup. substitute flag = 1 on substitution.
% Pure standard discrete blocks; all arithmetic is exact in double
% (inputs and outputs are multiples of 1/16 in a small range).

name = 'cold_store_fusion';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StopTime', '1');

% ---- root inports (port order: live, backup)
add_block('simulink/Sources/In1', [name '/live'], 'Port', '1', ...
    'PortDimensions', '3', 'OutDataTypeStr', 'fixdt(1,13,4)', ...
    'SampleTime', '0.125', 'Position', [30 40 60 54]);
add_block('simulink/Sources/In1', [name '/backup'], 'Port', '2', ...
    'PortDimensions', '3', 'OutDataTypeStr', 'fixdt(1,13,4)', ...
    'SampleTime', '0.125', 'Position', [30 240 60 254]);

% ---- to double (exact)
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/L_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [120 40 160 54]);
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/B_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [120 240 160 254]);
add_line(name, 'live/1', 'L_dbl/1');
add_line(name, 'backup/1', 'B_dbl/1');

% ---- range check on live: -40 <= L <= 90
add_block('simulink/Sources/Constant', [name '/lo_c'], 'Value', '[-40;-40;-40]', ...
    'OutDataTypeStr', 'double', 'Position', [120 100 160 116]);
add_block('simulink/Sources/Constant', [name '/hi_c'], 'Value', '[90;90;90]', ...
    'OutDataTypeStr', 'double', 'Position', [120 130 160 146]);
add_block('simulink/Logic and Bit Operations/Relational Operator', [name '/ge_lo'], ...
    'Operator', '>=', 'Position', [200 90 240 120]);
add_block('simulink/Logic and Bit Operations/Relational Operator', [name '/le_hi'], ...
    'Operator', '<=', 'Position', [200 130 240 160]);
add_line(name, 'L_dbl/1', 'ge_lo/1');
add_line(name, 'lo_c/1', 'ge_lo/2');
add_line(name, 'L_dbl/1', 'le_hi/1');
add_line(name, 'hi_c/1', 'le_hi/2');
add_block('simulink/Logic and Bit Operations/Logical Operator', [name '/in_range'], ...
    'Operator', 'AND', 'Inputs', '2', 'Position', [280 110 320 140]);
add_line(name, 'ge_lo/1', 'in_range/1');
add_line(name, 'le_hi/1', 'in_range/2');

% ---- discrepancy check: |L - B| <= 1.5
add_block('simulink/Math Operations/Sum', [name '/diff'], 'Inputs', '+-', ...
    'Position', [200 200 230 230]);
add_line(name, 'L_dbl/1', 'diff/1');
add_line(name, 'B_dbl/1', 'diff/2');
add_block('simulink/Math Operations/Abs', [name '/absdiff'], 'Position', [260 205 290 225]);
add_line(name, 'diff/1', 'absdiff/1');
add_block('simulink/Sources/Constant', [name '/tol_c'], 'Value', '[1.5;1.5;1.5]', ...
    'OutDataTypeStr', 'double', 'Position', [260 250 300 266]);
add_block('simulink/Logic and Bit Operations/Relational Operator', [name '/close'], ...
    'Operator', '<=', 'Position', [330 205 370 235]);
add_line(name, 'absdiff/1', 'close/1');
add_line(name, 'tol_c/1', 'close/2');

% ---- keep = in_range AND close
add_block('simulink/Logic and Bit Operations/Logical Operator', [name '/keep'], ...
    'Operator', 'AND', 'Inputs', '2', 'Position', [400 150 440 180]);
add_line(name, 'in_range/1', 'keep/1');
add_line(name, 'close/1', 'keep/2');
add_block('simulink/Logic and Bit Operations/Logical Operator', [name '/subst'], ...
    'Operator', 'NOT', 'Position', [400 210 440 240]);
add_line(name, 'keep/1', 'subst/1');

% ---- selection: keep*L + (not keep)*B, all exact
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/keep_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [470 150 510 180]);
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/subst_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [470 210 510 240]);
add_line(name, 'keep/1', 'keep_dbl/1');
add_line(name, 'subst/1', 'subst_dbl/1');
add_block('simulink/Math Operations/Product', [name '/pickL'], 'Inputs', '**', ...
    'Position', [540 100 570 130]);
add_block('simulink/Math Operations/Product', [name '/pickB'], 'Inputs', '**', ...
    'Position', [540 230 570 260]);
add_line(name, 'keep_dbl/1', 'pickL/1');
add_line(name, 'L_dbl/1', 'pickL/2');
add_line(name, 'subst_dbl/1', 'pickB/1');
add_line(name, 'B_dbl/1', 'pickB/2');
add_block('simulink/Math Operations/Sum', [name '/select'], 'Inputs', '++', ...
    'Position', [610 160 640 200]);
add_line(name, 'pickL/1', 'select/1');
add_line(name, 'pickB/1', 'select/2');

% ---- root outputs
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/temp_fix'], ...
    'OutDataTypeStr', 'fixdt(1,13,4)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on', 'Position', [680 165 720 195]);
add_line(name, 'select/1', 'temp_fix/1');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/flag_fix'], ...
    'OutDataTypeStr', 'fixdt(0,3,1)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on', 'Position', [470 290 510 320]);
add_line(name, 'subst/1', 'flag_fix/1');

add_block('simulink/Sinks/Out1', [name '/temperature'], 'Port', '1', ...
    'Position', [770 170 800 184]);
add_block('simulink/Sinks/Out1', [name '/substitute'], 'Port', '2', ...
    'Position', [570 290 600 304]);
add_line(name, 'temp_fix/1', 'temperature/1');
add_line(name, 'flag_fix/1', 'substitute/1');

