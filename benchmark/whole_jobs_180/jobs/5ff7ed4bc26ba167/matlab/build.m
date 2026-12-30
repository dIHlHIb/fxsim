function mdl = build()
%BUILD Kiln flight inventory model (discrete, Ts = 1 s, root ports as specified).
%   Three positions (preheat, soak, cool) are Unit Delays. Each tick:
%     keep  = (purge ~= 1)
%     adv   = (advance == 1) AND keep
%   purge: all positions cleared, delivered 0.
%   advance: cool->delivered, soak->cool, preheat->soak, feed->preheat.
%   otherwise: hold, delivered 0.

mdl = 'kiln_inventory';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '1', 'StopTime', '10');

P = [mdl '/'];
L_IN  = 'simulink/Sources/In1';
L_OUT = 'simulink/Sinks/Out1';
L_UD  = 'simulink/Discrete/Unit Delay';
L_SW  = 'simulink/Signal Routing/Switch';
L_CMP = 'simulink/Logic and Bit Operations/Compare To Constant';
L_AND = 'simulink/Logic and Bit Operations/Logical Operator';
L_SUM = 'simulink/Math Operations/Sum';
L_CON = 'simulink/Sources/Constant';
L_DTC = 'simulink/Signal Attributes/Data Type Conversion';

% ---- root inports -------------------------------------------------------
feedB  = addIn(P, L_IN, 'feed',    [30 40 60 56],   'fixdt(0,5,0)', 1);
advB   = addIn(P, L_IN, 'advance', [30 120 60 136], 'fixdt(0,3,0)', 2);
purgeB = addIn(P, L_IN, 'purge',   [30 200 60 216], 'fixdt(0,3,0)', 3);

% ---- command decode -----------------------------------------------------
advOn = add_block(L_CMP, [P 'advance_is_1']);
set_param(advOn, 'relop', '==', 'const', '1', 'OutDataTypeStr', 'boolean', ...
    'Position', [110 118 170 142]);
keep = add_block(L_CMP, [P 'purge_not_1']);
set_param(keep, 'relop', '~=', 'const', '1', 'OutDataTypeStr', 'boolean', ...
    'Position', [110 198 170 222]);
advEff = add_block(L_AND, [P 'advance_and_keep']);
set_param(advEff, 'Operator', 'AND', 'Inputs', '2', 'Position', [220 140 250 170]);
add_line(mdl, 'advance/1', 'advance_is_1/1');
add_line(mdl, 'purge/1', 'purge_not_1/1');
add_line(mdl, 'advance_is_1/1', 'advance_and_keep/1');
add_line(mdl, 'purge_not_1/1', 'advance_and_keep/2');

% ---- state (Unit Delays), next-state values defined below ---------------
pD = addUD(P, 'preheat_z', [60 300 90 320]);
sD = addUD(P, 'soak_z',    [60 340 90 360]);
cD = addUD(P, 'cool_z',    [60 380 90 400]);

zero5 = add_block(L_CON, [P 'zero5']);
set_param(zero5, 'Value', '0', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'SampleTime', '-1', 'Position', [120 260 150 280]);

% preheat: keep ? (adv ? feed : preheat) : 0
swP_adv = addSW(P, 'pre_sel_adv', [200 280 240 320]);
swP_keep = addSW(P, 'pre_next', [300 280 340 320]);
% soak: keep ? (adv ? preheat : soak) : 0
swS_adv = addSW(P, 'soak_sel_adv', [200 340 240 380]);
swS_keep = addSW(P, 'soak_next', [300 340 340 380]);
% cool: keep ? (adv ? soak : cool) : 0
swC_adv = addSW(P, 'cool_sel_adv', [200 400 240 440]);
swC_keep = addSW(P, 'cool_next', [300 400 340 440]);
% delivered: advEff ? cool : 0
swD = addSW(P, 'delivered_sel', [300 160 340 200]);

% wire switches: Switch ports 1=true-input, 2=control, 3=false-input
add_line(mdl, 'feed/1', 'pre_sel_adv/1');
add_line(mdl, 'advance_is_1/1', 'pre_sel_adv/2');
add_line(mdl, 'preheat_z/1', 'pre_sel_adv/3');
add_line(mdl, 'pre_sel_adv/1', 'pre_next/1');
add_line(mdl, 'purge_not_1/1', 'pre_next/2');
add_line(mdl, 'zero5/1', 'pre_next/3');

add_line(mdl, 'preheat_z/1', 'soak_sel_adv/1');
add_line(mdl, 'advance_is_1/1', 'soak_sel_adv/2');
add_line(mdl, 'soak_z/1', 'soak_sel_adv/3');
add_line(mdl, 'soak_sel_adv/1', 'soak_next/1');
add_line(mdl, 'purge_not_1/1', 'soak_next/2');
add_line(mdl, 'zero5/1', 'soak_next/3');

add_line(mdl, 'soak_z/1', 'cool_sel_adv/1');
add_line(mdl, 'advance_is_1/1', 'cool_sel_adv/2');
add_line(mdl, 'cool_z/1', 'cool_sel_adv/3');
add_line(mdl, 'cool_sel_adv/1', 'cool_next/1');
add_line(mdl, 'purge_not_1/1', 'cool_next/2');
add_line(mdl, 'zero5/1', 'cool_next/3');

add_line(mdl, 'cool_z/1', 'delivered_sel/1');
add_line(mdl, 'advance_and_keep/1', 'delivered_sel/2');
add_line(mdl, 'zero5/1', 'delivered_sel/3');

% unit-delay inputs
add_line(mdl, 'pre_next/1', 'preheat_z/1');
add_line(mdl, 'soak_next/1', 'soak_z/1');
add_line(mdl, 'cool_next/1', 'cool_z/1');

% ---- outputs --------------------------------------------------------------
sumB = add_block(L_SUM, [P 'inventory_sum']);
set_param(sumB, 'Inputs', '+++', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'Position', [400 300 430 360]);
add_line(mdl, 'pre_next/1', 'inventory_sum/1');
add_line(mdl, 'soak_next/1', 'inventory_sum/2');
add_line(mdl, 'cool_next/1', 'inventory_sum/3');

busyCmp = add_block(L_CMP, [P 'inventory_ge_13']);
set_param(busyCmp, 'relop', '>=', 'const', '13', 'OutDataTypeStr', 'boolean', ...
    'Position', [460 310 520 330]);
add_line(mdl, 'inventory_sum/1', 'inventory_ge_13/1');
busyDT = add_block(L_DTC, [P 'busy_cast']);
set_param(busyDT, 'OutDataTypeStr', 'fixdt(0,3,0)', 'Position', [560 310 600 330]);
add_line(mdl, 'inventory_ge_13/1', 'busy_cast/1');

addOut(P, 'delivered', [520 160 560 180], 'fixdt(0,5,0)', 1);
addOut(P, 'soak',      [520 280 560 300], 'fixdt(0,5,0)', 2);
addOut(P, 'inventory', [520 300 560 320], 'fixdt(0,6,0)', 3);
addOut(P, 'busy',      [640 310 680 330], 'fixdt(0,3,0)', 4);

add_line(mdl, 'delivered_sel/1', 'delivered/1');
add_line(mdl, 'soak_next/1', 'soak/1');
add_line(mdl, 'inventory_sum/1', 'inventory/1');
add_line(mdl, 'busy_cast/1', 'busy/1');

end

% ======================================================================
function b = addIn(P, lib, nm, pos, dt, idx)
b = add_block(lib, [P nm], 'Position', pos);
set_param(b, 'OutDataTypeStr', dt, 'PortDimensions', '1', 'SampleTime', '1', ...
    'Port', num2str(idx));
end

function b = addOut(P, nm, pos, dt, idx)
b = add_block('simulink/Sinks/Out1', [P nm], 'Position', pos);
set_param(b, 'OutDataTypeStr', dt, 'Port', num2str(idx), 'SampleTime', '1');
end

function b = addUD(P, nm, pos)
b = add_block('simulink/Discrete/Unit Delay', [P nm], 'Position', pos);
set_param(b, 'InitialCondition', '0', 'SampleTime', '1');
end

function b = addSW(P, nm, pos)
b = add_block('simulink/Signal Routing/Switch', [P nm], 'Position', pos);
set_param(b, 'Criteria', 'u2 > Threshold', 'Threshold', '0');
end
