function mdl = build()
%BUILD  Three-probe pressure frame encoder (combinational, fixed step 1/64 s).
%   Widths: BaseBits = 10 (fixdt(1,10,6) Base field), SpanBits = 9
%   (fixdt(0,9,5) Span fields), 4 integer bits per field.
%   Cost = 10 + 3*9 = 37 <= 39.
%   Error check: Base rounding <= 1/128; each span rounding <= 1/64;
%   sum <= 3/128 for every lane.
BaseBits = 10;
SpanBits = 9;
IntBits  = 4;
FB = BaseBits - IntBits;   % Base fraction bits
FS = SpanBits - IntBits;   % Span fraction bits
T  = '0.015625';

mdl = 'pressure_frame';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', T);

% ---- root inport: Probe fixdt(1,13,8), 1-D vector of 3
pin = add_block('simulink/Sources/In1', [mdl '/Probe'], 'Position', [20 100 50 114]);
set_param(pin, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,13,8)', ...
    'PortDimensions', '[3]', 'SampleTime', T);

dmx = add_block('simulink/Signal Routing/Demux', [mdl '/Lanes'], ...
    'Position', [90 90 100 130]);
set_param(dmx, 'Outputs', '3');
add_line(mdl, 'Probe/1', 'Lanes/1', 'autorouting', 'on');

% ---- calibrated pressures c_i = k_i * probe_i (double, exact dyadic)
gains = [1.25, 0.75, -0.5];
cnames = {'C1','C2','C3'};
for i = 1:3
    y0 = 40 + (i-1)*80;
    dbl = add_block('simulink/Signal Attributes/Data Type Conversion', ...
        [mdl '/ToDbl' num2str(i)], 'Position', [130 y0 170 y0+30]);
    set_param(dbl, 'OutDataTypeStr', 'double');
    add_line(mdl, sprintf('Lanes/%d', i), sprintf('ToDbl%d/1', i), 'autorouting', 'on');
    g = add_block('simulink/Math Operations/Gain', [mdl '/' cnames{i}], ...
        'Position', [200 y0 240 y0+30]);
    set_param(g, 'Gain', sprintf('%.17g', gains(i)));
    add_line(mdl, sprintf('ToDbl%d/1', i), sprintf('%s/1', cnames{i}), 'autorouting', 'on');
end

% ---- Base target = min of calibrated pressures (unrounded)
mn = add_block('simulink/Math Operations/MinMax', [mdl '/MinCal'], ...
    'Position', [290 100 330 170]);
set_param(mn, 'Function', 'min', 'Inputs', '3');
for i = 1:3
    add_line(mdl, sprintf('%s/1', cnames{i}), sprintf('MinCal/%d', i), 'autorouting', 'on');
end

% ---- Base encoder: round to nearest (ties toward +inf), saturate, widen
baseQ = quantizer_chain(mdl, 'Base', 'MinCal/1', FB, -8, 8 - 2^(-FB), ...
    'fixdt(1,15,10)', [360 100], T);

% ---- Span encoders: S_i = c_i - B (unrounded B), then same quantizer
muxSpan = add_block('simulink/Signal Routing/Mux', [mdl '/SpanMux'], ...
    'Position', [900 100 910 220]);
set_param(muxSpan, 'Inputs', '3');
for i = 1:3
    y0 = 40 + (i-1)*80;
    sm = add_block('simulink/Math Operations/Sum', [mdl '/SpanDiff' num2str(i)], ...
        'Position', [290 y0+200 320 y0+230]);
    set_param(sm, 'Inputs', '+-');
    add_line(mdl, sprintf('%s/1', cnames{i}), sprintf('SpanDiff%d/1', i), 'autorouting', 'on');
    add_line(mdl, 'MinCal/1', sprintf('SpanDiff%d/2', i), 'autorouting', 'on');
    sq = quantizer_chain(mdl, sprintf('Span%d', i), sprintf('SpanDiff%d/1', i), ...
        FS, 0, 16 - 2^(-FS), 'fixdt(0,15,10)', [360 y0+200], T);
    add_line(mdl, [sq '/1'], sprintf('SpanMux/%d', i), 'autorouting', 'on');
end

% ---- constant width indicators
cB = add_block('simulink/Sources/Constant', [mdl '/BaseBitsConst'], ...
    'Position', [360 380 400 400]);
set_param(cB, 'Value', num2str(BaseBits), 'OutDataTypeStr', 'fixdt(0,6,1)', ...
    'SampleTime', T);
cS = add_block('simulink/Sources/Constant', [mdl '/SpanBitsConst'], ...
    'Position', [360 430 400 450]);
set_param(cS, 'Value', num2str(SpanBits), 'OutDataTypeStr', 'fixdt(0,6,1)', ...
    'SampleTime', T);

% ---- root outports, in listed order
outs = {'Base', 'Span', 'BaseBits', 'SpanBits'};
srcs = {baseQ, 'SpanMux', 'BaseBitsConst', 'SpanBitsConst'};
types = {'fixdt(1,15,10)', 'fixdt(0,15,10)', 'fixdt(0,6,1)', 'fixdt(0,6,1)'};
dims  = {'1', '[3]', '1', '1'};
for k = 1:4
    o = add_block('simulink/Sinks/Out1', [mdl '/' outs{k}], ...
        'Position', [1000 40+(k-1)*90 1030 54+(k-1)*90]);
    set_param(o, 'Port', num2str(k), 'OutDataTypeStr', types{k}, ...
        'SampleTime', T);
    src = srcs{k};
    if ~endsWith(src, '/1') && ~any(src == '/')
        src = [src '/1'];
    end
    add_line(mdl, src, [outs{k} '/1'], 'autorouting', 'on');
end
end

function out = quantizer_chain(mdl, name, srcPort, F, lo, hi, outType, pos, T)
%QUANTIZER_CHAIN  nearest (ties +inf) rounding to 2^-F, saturation, cast.
%   floor(x*2^F + 1/2) * 2^-F, then saturate to [lo, hi], then cast.
x = pos(1); y = pos(2);
g1 = add_block('simulink/Math Operations/Gain', [mdl '/' name 'Scale'], ...
    'Position', [x y x+40 y+25]);
set_param(g1, 'Gain', sprintf('%.17g', 2^F));
b = add_block('simulink/Math Operations/Bias', [mdl '/' name 'Half'], ...
    'Position', [x+60 y x+100 y+25]);
set_param(b, 'Bias', '0.5');
r = add_block('simulink/Math Operations/Rounding Function', [mdl '/' name 'Floor'], ...
    'Position', [x+120 y x+160 y+25]);
set_param(r, 'Operator', 'floor');
g2 = add_block('simulink/Math Operations/Gain', [mdl '/' name 'Unscale'], ...
    'Position', [x+180 y x+220 y+25]);
set_param(g2, 'Gain', sprintf('%.17g', 2^(-F)));
s = add_block('simulink/Discontinuities/Saturation', [mdl '/' name 'Sat'], ...
    'Position', [x+240 y x+280 y+25]);
set_param(s, 'UpperLimit', sprintf('%.17g', hi), 'LowerLimit', sprintf('%.17g', lo));
c = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/' name 'Cast'], ...
    'Position', [x+300 y x+340 y+25]);
set_param(c, 'OutDataTypeStr', outType, 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');
add_line(mdl, srcPort, [name 'Scale/1'], 'autorouting', 'on');
add_line(mdl, [name 'Scale/1'], [name 'Half/1'], 'autorouting', 'on');
add_line(mdl, [name 'Half/1'], [name 'Floor/1'], 'autorouting', 'on');
add_line(mdl, [name 'Floor/1'], [name 'Unscale/1'], 'autorouting', 'on');
add_line(mdl, [name 'Unscale/1'], [name 'Sat/1'], 'autorouting', 'on');
add_line(mdl, [name 'Sat/1'], [name 'Cast/1'], 'autorouting', 'on');
out = [name 'Cast'];
end
