function mdl = build()
%BUILD Construct the screw-feeder closed-loop model in memory and return its name.
%   Root Inports : demand fixdt(1,11,5), drag fixdt(1,10,5)
%   Root Outports: speed  fixdt(1,12,5), drive fixdt(1,13,6)
%   Sample period 0.0625 s on all ports.
%
%   Per tick k (v = speed state, vp = previous speed, both 0 at start):
%     u     = sat[-2,2]( 2*(demand - v) - 0.5*(v - vp) )
%     next  = floor32( sat[-7,7]( v + (u - drag)/4 ) )   (floor to 1/32)
%   Outputs at tick k: speed = v, drive = u.
%   All internal arithmetic is double; every intermediate is a dyadic
%   rational of small magnitude, so it is exact.

Ts = 0.0625;
mdl = 'screw_feeder_loop';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts), 'StartTime', '0', 'StopTime', '10');

% ---- root ports -----------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/demand'], 'Position', [30 40 60 54]);
set_param([mdl '/demand'], 'OutDataTypeStr', 'fixdt(1,11,5)', 'SampleTime', num2str(Ts), 'PortDimensions', '1');
add_block('simulink/Sources/In1', [mdl '/drag'], 'Position', [30 260 60 274]);
set_param([mdl '/drag'], 'Port', '2', 'OutDataTypeStr', 'fixdt(1,10,5)', 'SampleTime', num2str(Ts), 'PortDimensions', '1');
add_block('simulink/Sinks/Out1', [mdl '/speed'], 'Position', [1000 60 1030 74]);
set_param([mdl '/speed'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,12,5)', 'SampleTime', num2str(Ts));
add_block('simulink/Sinks/Out1', [mdl '/drive'], 'Position', [1000 380 1030 394]);
set_param([mdl '/drive'], 'Port', '2', 'OutDataTypeStr', 'fixdt(1,13,6)', 'SampleTime', num2str(Ts));

% ---- inputs to double -----------------------------------------------------
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/demand_d'], 'Position', [100 40 150 70]);
set_param([mdl '/demand_d'], 'OutDataTypeStr', 'double');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/drag_d'], 'Position', [100 255 150 285]);
set_param([mdl '/drag_d'], 'OutDataTypeStr', 'double');

% ---- state: speed v and previous speed vp -----------------------------------
add_block('simulink/Discrete/Unit Delay', [mdl '/v_state'], 'Position', [330 100 370 130]);
set_param([mdl '/v_state'], 'InitialCondition', '0', 'SampleTime', num2str(Ts));
add_block('simulink/Discrete/Unit Delay', [mdl '/vp_state'], 'Position', [330 170 370 200]);
set_param([mdl '/vp_state'], 'InitialCondition', '0', 'SampleTime', num2str(Ts));

% ---- regulator: u_req = 2*(demand - v) - 0.5*(v - vp) ---------------------
add_block('simulink/Math Operations/Sum', [mdl '/err'], 'Position', [200 40 225 70]);
set_param([mdl '/err'], 'Inputs', '+-');
add_block('simulink/Math Operations/Gain', [mdl '/g_err'], 'Position', [260 40 290 70]);
set_param([mdl '/g_err'], 'Gain', '2');
add_block('simulink/Math Operations/Sum', [mdl '/dv'], 'Position', [400 170 425 200]);
set_param([mdl '/dv'], 'Inputs', '+-');
add_block('simulink/Math Operations/Gain', [mdl '/g_dv'], 'Position', [450 170 480 200]);
set_param([mdl '/g_dv'], 'Gain', '0.5');
add_block('simulink/Math Operations/Sum', [mdl '/ureq'], 'Position', [520 60 545 90]);
set_param([mdl '/ureq'], 'Inputs', '+-');

% ---- drive limit [-2, 2] ----------------------------------------------------
add_block('simulink/Discontinuities/Saturation', [mdl '/drive_lim'], 'Position', [580 55 620 95]);
set_param([mdl '/drive_lim'], 'UpperLimit', '2', 'LowerLimit', '-2');

% ---- plant: next = v + (u - drag)/4 -----------------------------------------
add_block('simulink/Math Operations/Sum', [mdl '/net'], 'Position', [660 255 685 285]);
set_param([mdl '/net'], 'Inputs', '+-');
add_block('simulink/Math Operations/Gain', [mdl '/g_quarter'], 'Position', [710 255 740 285]);
set_param([mdl '/g_quarter'], 'Gain', '0.25');
add_block('simulink/Math Operations/Sum', [mdl '/nxt'], 'Position', [770 100 795 130]);
set_param([mdl '/nxt'], 'Inputs', '++');
add_block('simulink/Discontinuities/Saturation', [mdl '/speed_lim'], 'Position', [830 95 870 135]);
set_param([mdl '/speed_lim'], 'UpperLimit', '7', 'LowerLimit', '-7');

% ---- quantise down to 1/32: floor(32*x)/32 ----------------------------------
add_block('simulink/Math Operations/Gain', [mdl '/to_grid'], 'Position', [890 100 920 130]);
set_param([mdl '/to_grid'], 'Gain', '32');
add_block('simulink/Math Operations/Rounding Function', [mdl '/floor_q'], 'Position', [940 100 970 130]);
set_param([mdl '/floor_q'], 'Operator', 'floor');
add_block('simulink/Math Operations/Gain', [mdl '/from_grid'], 'Position', [990 100 1020 130]);
set_param([mdl '/from_grid'], 'Gain', '1/32');

% ---- output conversions -----------------------------------------------------
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/speed_fx'], 'Position', [440 20 490 40]);
set_param([mdl '/speed_fx'], 'OutDataTypeStr', 'fixdt(1,12,5)', 'RndMeth', 'Floor');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/drive_fx'], 'Position', [640 400 690 430]);
set_param([mdl '/drive_fx'], 'OutDataTypeStr', 'fixdt(1,13,6)', 'RndMeth', 'Floor');

% ---- wiring -----------------------------------------------------------------
add_line(mdl, 'demand/1', 'demand_d/1');
add_line(mdl, 'drag/1', 'drag_d/1');
% v (speed state) feeds the error, the dv term, the plant sum and the output;
% vp (previous speed) takes v as input
add_line(mdl, 'v_state/1', 'vp_state/1');
add_line(mdl, 'v_state/1', 'err/2');
add_line(mdl, 'demand_d/1', 'err/1');
add_line(mdl, 'err/1', 'g_err/1');
add_line(mdl, 'v_state/1', 'dv/1');
add_line(mdl, 'vp_state/1', 'dv/2');
add_line(mdl, 'dv/1', 'g_dv/1');
add_line(mdl, 'g_err/1', 'ureq/1');
add_line(mdl, 'g_dv/1', 'ureq/2');
add_line(mdl, 'ureq/1', 'drive_lim/1');
add_line(mdl, 'drive_lim/1', 'net/1');
add_line(mdl, 'drag_d/1', 'net/2');
add_line(mdl, 'net/1', 'g_quarter/1');
add_line(mdl, 'v_state/1', 'nxt/1');
add_line(mdl, 'g_quarter/1', 'nxt/2');
add_line(mdl, 'nxt/1', 'speed_lim/1');
add_line(mdl, 'speed_lim/1', 'to_grid/1');
add_line(mdl, 'to_grid/1', 'floor_q/1');
add_line(mdl, 'floor_q/1', 'from_grid/1');
add_line(mdl, 'from_grid/1', 'v_state/1');
add_line(mdl, 'v_state/1', 'speed_fx/1');
add_line(mdl, 'drive_lim/1', 'drive_fx/1');
add_line(mdl, 'speed_fx/1', 'speed/1');
add_line(mdl, 'drive_fx/1', 'drive/1');
end
