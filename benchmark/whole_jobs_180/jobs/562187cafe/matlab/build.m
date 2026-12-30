function mdl = build()
%BUILD Intermittent rack mass accounting model (four pockets, fixed point).
%   Returns the name of the loaded Simulink model. Discrete, fixed-step,
%   T = 0.5 s on every root port. Ticks: state is held in four Unit Delay
%   blocks (pockets 1..4), outputs are combinational from the current inputs
%   and the pocket states, so there is no extra latency.
%
%   Per tick (flush and advance are 0/1 flags):
%     flush=1            : all pockets -> 0, dropped = 0, charge discarded
%     flush=0, advance=1 : p1 <- charge, p2 <- p1, p3 <- p2, p4 <- p3,
%                          dropped = old p4
%     flush=0, advance=0 : pockets kept, charge ignored, dropped = 0
%   held = p1+p2+p3+p4 after the action.

mdl = 'rack_mass_accounting';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverMode', 'SingleTasking', 'SolverType', 'Fixed-step', ...
    'Solver', 'FixedStepDiscrete', 'FixedStep', '0.5', ...
    'StartTime', '0.0', 'StopTime', '10.0');

T     = '0.5';
DT_CH = 'fixdt(0,10,4)';   % charge and pockets and dropped
DT_FL = 'fixdt(0,2,1)';    % advance and flush flags
DT_HD = 'fixdt(0,13,4)';   % held

% ---- root inports -------------------------------------------------------
inCh  = addB(mdl, 'simulink/Sources/In1', 'charge',  [20 40 50 54]);
set_param(inCh, 'Port', '1', 'PortDimensions', '1', ...
    'OutDataTypeStr', DT_CH, 'SampleTime', T);
inAdv = addB(mdl, 'simulink/Sources/In1', 'advance', [20 120 50 134]);
set_param(inAdv, 'Port', '2', 'PortDimensions', '1', ...
    'OutDataTypeStr', DT_FL, 'SampleTime', T);
inFl  = addB(mdl, 'simulink/Sources/In1', 'flush',   [20 200 50 214]);
set_param(inFl, 'Port', '3', 'PortDimensions', '1', ...
    'OutDataTypeStr', DT_FL, 'SampleTime', T);

% ---- control logic ------------------------------------------------------
cAdv = addB(mdl, 'simulink/Logic and Bit Operations/Compare To Constant', ...
    'is_advance', [110 118 170 138]);
set_param(cAdv, 'relop', '==', 'const', '1');
cFl  = addB(mdl, 'simulink/Logic and Bit Operations/Compare To Constant', ...
    'is_flush', [110 198 170 218]);
set_param(cFl, 'relop', '==', 'const', '1');
nFl  = addB(mdl, 'simulink/Logic and Bit Operations/Logical Operator', ...
    'not_flush', [200 198 230 218]);
set_param(nFl, 'Operator', 'NOT', 'Inputs', '1');
shiftOn = addB(mdl, 'simulink/Logic and Bit Operations/Logical Operator', ...
    'shift_on', [260 150 290 190]);
set_param(shiftOn, 'Operator', 'AND', 'Inputs', '2');

zeroC = addB(mdl, 'simulink/Sources/Constant', 'zero', [250 40 280 60]);
set_param(zeroC, 'Value', '0', 'OutDataTypeStr', DT_CH);

% ---- pockets ------------------------------------------------------------
% Unit Delay outputs p(i) are the stored pockets; N(i) are the next values.
nPk = 4;
ud = cell(1, nPk);
zs = cell(1, nPk);   % flush -> zero, else hold
ns = cell(1, nPk);   % advance -> shift source, else zs
for i = 1:nPk
    y0 = 300 + (i-1)*110;
    ud{i} = addB(mdl, 'simulink/Discrete/Unit Delay', sprintf('pocket%d', i), ...
        [640 y0 670 y0+30]);
    set_param(ud{i}, 'InitialCondition', '0', 'SampleTime', T);

    zs{i} = addB(mdl, 'simulink/Signal Routing/Switch', sprintf('clr%d', i), ...
        [400 y0 440 y0+40]);
    set_param(zs{i}, 'Criteria', 'u2 >= Threshold', 'Threshold', '0.5', ...
        'OutDataTypeStr', DT_CH);

    ns{i} = addB(mdl, 'simulink/Signal Routing/Switch', sprintf('nxt%d', i), ...
        [500 y0 540 y0+40]);
    set_param(ns{i}, 'Criteria', 'u2 >= Threshold', 'Threshold', '0.5', ...
        'OutDataTypeStr', DT_CH);
end

% ---- dropped output (old p4 only on a shift) ----------------------------
dSw = addB(mdl, 'simulink/Signal Routing/Switch', 'dropped_sel', [580 560 620 600]);
set_param(dSw, 'Criteria', 'u2 >= Threshold', 'Threshold', '0.5', ...
    'OutDataTypeStr', DT_CH);

% ---- held sum -----------------------------------------------------------
hSum = addB(mdl, 'simulink/Math Operations/Sum', 'held_sum', [700 60 730 120]);
set_param(hSum, 'Inputs', '++++', 'IconShape', 'rectangular', ...
    'OutDataTypeStr', DT_HD, 'AccumDataTypeStr', DT_HD);

% ---- root outports ------------------------------------------------------
outHd = addB(mdl, 'simulink/Sinks/Out1', 'held', [800 70 830 84]);
set_param(outHd, 'Port', '1', 'OutDataTypeStr', DT_HD);
outDr = addB(mdl, 'simulink/Sinks/Out1', 'dropped', [700 585 730 599]);
set_param(outDr, 'Port', '2', 'OutDataTypeStr', DT_CH);

% ---- wiring -------------------------------------------------------------
L = @(a, pa, b, pb) add_line(mdl, [a '/' num2str(pa)], [b '/' num2str(pb)], ...
    'autorouting', 'on');
nm = @(h) h(numel(mdl)+2:end);

L(nm(inAdv), 1, nm(cAdv), 1);
L(nm(inFl),  1, nm(cFl),  1);
L(nm(cFl),   1, nm(nFl),  1);
L(nm(cAdv),  1, nm(shiftOn), 1);
L(nm(nFl),   1, nm(shiftOn), 2);

for i = 1:nPk
    % flush -> zero else hold current pocket
    L(nm(zeroC), 1, nm(zs{i}), 1);
    L(nm(cFl),   1, nm(zs{i}), 2);
    L(nm(ud{i}), 1, nm(zs{i}), 3);
    % shift -> source else flush/hold value
    if i == 1
        L(nm(inCh), 1, nm(ns{i}), 1);
    else
        L(nm(ud{i-1}), 1, nm(ns{i}), 1);
    end
    L(nm(shiftOn), 1, nm(ns{i}), 2);
    L(nm(zs{i}),   1, nm(ns{i}), 3);
    % pocket state update
    L(nm(ns{i}), 1, nm(ud{i}), 1);
end

% dropped = old p4 when shifting, else 0
L(nm(ud{nPk}), 1, nm(dSw), 1);
L(nm(shiftOn), 1, nm(dSw), 2);
L(nm(zeroC),   1, nm(dSw), 3);
L(nm(dSw),     1, nm(outDr), 1);

% held = sum of next pocket values
for i = 1:nPk
    L(nm(ns{i}), 1, nm(hSum), i);
end
L(nm(hSum), 1, nm(outHd), 1);
end

function b = addB(mdl, src, name, pos)
add_block(src, [mdl '/' name], 'Position', pos);
b = [mdl '/' name];
end
