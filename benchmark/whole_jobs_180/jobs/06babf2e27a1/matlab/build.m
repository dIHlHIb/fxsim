function mdl = build()
%BUILD  Four-shot energy window meter (Simulink blocks only, no test stimulus).
%   Stored-word semantics (all arithmetic exact, F=4 for energies):
%     energy  fixdt(1,13,4)  word 0..4095  (mJ = word/16)
%     event   fixdt(1,7,1)   stored word 0..2 (code = stored word; real value word/2)
%     meter   fixdt(1,16,4)  sum of window after event, limited to 375 mJ (6000 words)
%     retired fixdt(1,13,4)  oldest entry removed on accept (code 1), else 0
%   Window state: four Unit Delay registers R1 (oldest) .. R4 (newest), zero at start.
%     code 0: hold; code 1: shift in energy as newest; code 2: all four zeros.

mdl = 'energy_window_meter';
if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);
open_system(mdl);

Ts  = '0.015625';
TW  = 'fixdt(1,13,4)';   % energy and window word format (exact for 0..4095)
TS  = 'fixdt(1,16,4)';   % sum / meter format (exact for up to 4*4095 words)
TE  = 'fixdt(1,7,1)';    % event format

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', '10', 'SaveOutput', 'off', 'SaveFormat', 'Array');

% ---- root ports -----------------------------------------------------------
inE = addb('simulink/Sources/In1', mdl, 'energy', 110, 60);
set_param(inE, 'Port', '1', 'OutDataTypeStr', TW, 'PortDimensions', '1', 'SampleTime', Ts);
inV = addb('simulink/Sources/In1', mdl, 'event', 110, 260);
set_param(inV, 'Port', '2', 'OutDataTypeStr', TE, 'PortDimensions', '1', 'SampleTime', Ts);

% ---- event decode ---------------------------------------------------------
% code 1 is stored word 1 = real 0.5 ; code 2 is stored word 2 = real 1.0
cAcc = addb('simulink/Logic and Bit Operations/Compare To Constant', mdl, 'is_accept', 230, 240);
set_param(cAcc, 'relop', '==', 'const', '0.5', 'OutDataTypeStr', 'boolean');
cRst = addb('simulink/Logic and Bit Operations/Compare To Constant', mdl, 'is_reset', 230, 300);
set_param(cRst, 'relop', '==', 'const', '1', 'OutDataTypeStr', 'boolean');
wire(mdl, inV, 1, cAcc, 1);
wire(mdl, inV, 1, cRst, 1);

% ---- window registers R1..R4 with next-state muxes ------------------------
% R_i next: reset ? 0 : (accept ? shift_i : R_i) ,  shift_i = R_{i+1} (i<4), energy (i=4)
ud = zeros(1,4); asw = zeros(1,4); bsw = zeros(1,4); zc = zeros(1,4);
for i = 1:4
    y = 80 + (i-1)*110;
    ud(i)  = addb('simulink/Discrete/Unit Delay', mdl, sprintf('R%d', i), 520, y + 15);
    set_param(ud(i), 'InitialCondition', '0', 'SampleTime', '-1');
    asw(i) = addb('simulink/Signal Routing/Switch', mdl, sprintf('accept_mux%d', i), 400, y);
    set_param(asw(i), 'Criteria', 'u2 ~= 0', 'OutDataTypeStr', TW);
    bsw(i) = addb('simulink/Signal Routing/Switch', mdl, sprintf('reset_mux%d', i), 300, y);
    set_param(bsw(i), 'Criteria', 'u2 ~= 0', 'OutDataTypeStr', TW);
    zc(i)  = addb('simulink/Sources/Constant', mdl, sprintf('zero%d', i), 240, y + 40);
    set_param(zc(i), 'Value', '0', 'OutDataTypeStr', TW, 'SampleTime', '-1');
end
% shift sources and data wiring
for i = 1:4
    % accept mux: in1 = shift value, in2 = accept, in3 = hold (R_i)
    if i < 4
        wire(mdl, ud(i+1), 1, asw(i), 1);
    else
        wire(mdl, inE, 1, asw(i), 1);
    end
    wire(mdl, cAcc, 1, asw(i), 2);
    wire(mdl, ud(i), 1, asw(i), 3);
    % reset mux: in1 = 0, in2 = reset, in3 = accept mux output
    wire(mdl, zc(i), 1, bsw(i), 1);
    wire(mdl, cRst, 1, bsw(i), 2);
    wire(mdl, asw(i), 1, bsw(i), 3);
    % register input is the next state
    wire(mdl, bsw(i), 1, ud(i), 1);
end

% ---- meter: sum of next window, limited to 375 mJ (6000 words) ------------
sm = addb('simulink/Math Operations/Sum', mdl, 'window_sum', 700, 200);
set_param(sm, 'Inputs', '++++', 'OutDataTypeStr', TS);
for i = 1:4
    wire(mdl, bsw(i), 1, sm, i);
end
sat = addb('simulink/Discontinuities/Saturation', mdl, 'limit_375', 830, 200);
set_param(sat, 'UpperLimit', '375', 'LowerLimit', '0', 'OutDataTypeStr', TS);
wire(mdl, sm, 1, sat, 1);

% ---- retired: oldest entry on accept, else zero ---------------------------
zr = addb('simulink/Sources/Constant', mdl, 'zero_retired', 700, 400);
set_param(zr, 'Value', '0', 'OutDataTypeStr', TW, 'SampleTime', '-1');
rsw = addb('simulink/Signal Routing/Switch', mdl, 'retired_mux', 830, 400);
set_param(rsw, 'Criteria', 'u2 ~= 0', 'OutDataTypeStr', TW);
wire(mdl, ud(1), 1, rsw, 1);
wire(mdl, cAcc, 1, rsw, 2);
wire(mdl, zr, 1, rsw, 3);

% ---- root outports ----------------------------------------------------------
outM = addb('simulink/Sinks/Out1', mdl, 'meter', 960, 200);
set_param(outM, 'Port', '1', 'OutDataTypeStr', TS, 'SampleTime', Ts);
wire(mdl, sat, 1, outM, 1);
outR = addb('simulink/Sinks/Out1', mdl, 'retired', 960, 400);
set_param(outR, 'Port', '2', 'OutDataTypeStr', TW, 'SampleTime', Ts);
wire(mdl, rsw, 1, outR, 1);

end

function h = addb(src, mdl, name, x, y)
h = add_block(src, [mdl '/' name], 'MakeNameUnique', 'on');
pos = get_param(h, 'Position');
w = pos(3) - pos(1); hgt = pos(4) - pos(2);
set_param(h, 'Position', [x y x + w y + hgt]);
end

function wire(mdl, src, sk, dst, dk)
% connect outport sk of block src to inport dk of block dst (handles)
ph = get_param(src, 'PortHandles');
pd = get_param(dst, 'PortHandles');
add_line(mdl, ph.Outport(sk), pd.Inport(dk), 'autorouting', 'on');
end
