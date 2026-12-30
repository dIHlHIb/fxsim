function mdl = build()
%BUILD Carousel seam counter (37 pockets, discrete, period 0.125 s).
%   Returns the name of the loaded Simulink model.
%
%   pocket(k)   = mod(pocket(k-1) + teeth(k), 37)   (pocket(-1) = 3)
%   crossing(k) = +1 if pocket(k-1)+teeth(k) >= 37 (forward seam passage)
%                 -1 if pocket(k-1)+teeth(k) <  0  (reverse seam passage)
%                  0 otherwise

mdl = 'carousel_seam_counter';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
Ts = '0.125';

set_param(mdl, 'Solver', 'FixedStepDiscrete', 'FixedStep', Ts, 'StopTime', '10');

% ---- root ports -------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/teeth'], ...
    'Position', [20 100 50 114]);
set_param([mdl '/teeth'], 'OutDataTypeStr', 'fixdt(1,6,0)', ...
    'PortDimensions', '1', 'SampleTime', Ts);

% ---- teeth to double --------------------------------------------------
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/t_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [90 95 130 120]);

% ---- state: previous pocket, initial 3 --------------------------------
add_block('simulink/Discrete/Unit Delay', [mdl '/prev_pocket'], ...
    'InitialCondition', '3', 'SampleTime', Ts, 'Position', [90 30 130 60]);

% raw = prev + teeth
add_block('simulink/Math Operations/Sum', [mdl '/raw'], ...
    'Inputs', '++', 'IconShape', 'rectangular', 'Position', [170 90 200 130]);

% forward / reverse seam detection
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/fwd_cmp'], ...
    'relop', '>=', 'const', '37', 'Position', [240 40 290 70]);
add_block('simulink/Logic and Bit Operations/Compare To Constant', [mdl '/back_cmp'], ...
    'relop', '<', 'const', '0', 'Position', [240 150 290 180]);

add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/fwd_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [320 40 360 70]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/back_dbl'], ...
    'OutDataTypeStr', 'double', 'Position', [320 150 360 180]);

add_block('simulink/Math Operations/Gain', [mdl '/wrap_fwd'], ...
    'Gain', '-37', 'Position', [390 40 420 70]);
add_block('simulink/Math Operations/Gain', [mdl '/wrap_back'], ...
    'Gain', '37', 'Position', [390 150 420 180]);

% new pocket (wrapped) = raw - 37*fwd + 37*back
add_block('simulink/Math Operations/Sum', [mdl '/wrap_sum'], ...
    'Inputs', '+++', 'IconShape', 'rectangular', 'Position', [460 90 490 130]);

% crossing = fwd - back
add_block('simulink/Math Operations/Sum', [mdl '/cross_sum'], ...
    'Inputs', '+-', 'IconShape', 'rectangular', 'Position', [460 200 490 240]);

% ---- outputs ----------------------------------------------------------
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/pocket_cv'], ...
    'OutDataTypeStr', 'fixdt(0,7,0)', 'Position', [530 95 570 125]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/cross_cv'], ...
    'OutDataTypeStr', 'fixdt(1,4,0)', 'Position', [530 205 570 235]);

add_block('simulink/Sinks/Out1', [mdl '/pocket'], ...
    'Position', [620 100 650 114]);
set_param([mdl '/pocket'], 'OutDataTypeStr', 'fixdt(0,7,0)', ...
    'PortDimensions', '1', 'SampleTime', Ts);
add_block('simulink/Sinks/Out1', [mdl '/crossing'], ...
    'Position', [620 210 650 224]);
set_param([mdl '/crossing'], 'OutDataTypeStr', 'fixdt(1,4,0)', ...
    'PortDimensions', '1', 'SampleTime', Ts);

% ---- wiring -----------------------------------------------------------
add_line(mdl, 'teeth/1', 't_dbl/1');
add_line(mdl, 't_dbl/1', 'raw/2');
add_line(mdl, 'prev_pocket/1', 'raw/1');
add_line(mdl, 'raw/1', 'fwd_cmp/1');
add_line(mdl, 'raw/1', 'back_cmp/1');
add_line(mdl, 'raw/1', 'wrap_sum/1');
add_line(mdl, 'fwd_cmp/1', 'fwd_dbl/1');
add_line(mdl, 'back_cmp/1', 'back_dbl/1');
add_line(mdl, 'fwd_dbl/1', 'wrap_fwd/1');
add_line(mdl, 'back_dbl/1', 'wrap_back/1');
add_line(mdl, 'wrap_fwd/1', 'wrap_sum/2');
add_line(mdl, 'wrap_back/1', 'wrap_sum/3');
add_line(mdl, 'wrap_sum/1', 'pocket_cv/1');
add_line(mdl, 'wrap_sum/1', 'prev_pocket/1', 'autorouting', 'on');
add_line(mdl, 'pocket_cv/1', 'pocket/1');
add_line(mdl, 'fwd_dbl/1', 'cross_sum/1');
add_line(mdl, 'back_dbl/1', 'cross_sum/2');
add_line(mdl, 'cross_sum/1', 'cross_cv/1');
add_line(mdl, 'cross_cv/1', 'crossing/1');
end
