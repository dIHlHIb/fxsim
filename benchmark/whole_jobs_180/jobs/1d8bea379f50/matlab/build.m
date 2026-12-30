function mdl = build()
%BUILD  Bore-gauge three-probe voltage frame compressor (Simulink model).
%   Returns the name of the loaded model. Combinational, no states,
%   fixed-step discrete at 0.0625 s, no latency.
%
%   Fixed allocation: A = baseBits = 9, B = offsetBits = 7 (cost 9+3*7 = 30 <= 31).
%   center    = floor(x*2^(A-5) + 1/2)                  (nearest, ties up)
%   C         = center * 2^(5-A)                         (mV)
%   offsets_i = floor((x + 3/4*trim_i - C)*2^(B-2) + 1/2) (nearest, ties up)
%   Errors: |C-x| <= 2^(4-A) = 1/32; reconstruction |C+offsets_i*2^(2-B)-t_i|
%   <= 2^(1-B) = 1/64.  All intermediate values are dyadic rationals with few
%   bits, so double arithmetic is exact here.

mdl = 'bore_gauge_codec';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
mdl = char(mdl);
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StopTime', '10');
Ts = '0.0625';

% ---- root inports ----
add_block('simulink/Sources/In1', [mdl '/datum'], 'Port', '1', ...
    'OutDataTypeStr', 'fixdt(1,13,8)', 'PortDimensions', '1', 'SampleTime', Ts);
add_block('simulink/Sources/In1', [mdl '/trim'], 'Port', '2', ...
    'OutDataTypeStr', 'fixdt(1,12,9)', 'PortDimensions', '3', 'SampleTime', Ts);

% ---- to double (exact real-world values) ----
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/datum_d'], ...
    'OutDataTypeStr', 'double');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/trim_d'], ...
    'OutDataTypeStr', 'double');
add_line(mdl, 'datum/1', 'datum_d/1', 'autorouting', 'on');
add_line(mdl, 'trim/1', 'trim_d/1', 'autorouting', 'on');

% ---- center code = floor(16*x + 1/2) ----
add_block('simulink/Math Operations/Gain', [mdl '/x16'], 'Gain', '16');
add_block('simulink/Math Operations/Bias', [mdl '/cbias'], 'Bias', '0.5');
add_block('simulink/Math Operations/Rounding Function', [mdl '/cfloor'], 'Operator', 'floor');
add_line(mdl, 'datum_d/1', 'x16/1', 'autorouting', 'on');
add_line(mdl, 'x16/1', 'cbias/1', 'autorouting', 'on');
add_line(mdl, 'cbias/1', 'cfloor/1', 'autorouting', 'on');

add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/center_t'], ...
    'OutDataTypeStr', 'fixdt(1,12,0)');
add_line(mdl, 'cfloor/1', 'center_t/1', 'autorouting', 'on');

% ---- C = code/16 mV ; e = x - C ----
add_block('simulink/Math Operations/Gain', [mdl '/Cgain'], 'Gain', '1/16');
add_line(mdl, 'cfloor/1', 'Cgain/1', 'autorouting', 'on');
add_block('simulink/Math Operations/Sum', [mdl '/e'], 'Inputs', '+-');
add_line(mdl, 'datum_d/1', 'e/1', 'autorouting', 'on');
add_line(mdl, 'Cgain/1', 'e/2', 'autorouting', 'on');

% ---- lane offsets: q_i = 3/4*trim_i + (x - C); off = floor(32*q + 1/2) ----
add_block('simulink/Math Operations/Gain', [mdl '/t75'], 'Gain', '0.75');
add_line(mdl, 'trim_d/1', 't75/1', 'autorouting', 'on');
add_block('simulink/Math Operations/Sum', [mdl '/q'], 'Inputs', '++');
add_line(mdl, 't75/1', 'q/1', 'autorouting', 'on');
add_line(mdl, 'e/1', 'q/2', 'autorouting', 'on');
add_block('simulink/Math Operations/Gain', [mdl '/x32'], 'Gain', '32');
add_line(mdl, 'q/1', 'x32/1', 'autorouting', 'on');
add_block('simulink/Math Operations/Bias', [mdl '/obias'], 'Bias', '0.5');
add_line(mdl, 'x32/1', 'obias/1', 'autorouting', 'on');
add_block('simulink/Math Operations/Rounding Function', [mdl '/ofloor'], 'Operator', 'floor');
add_line(mdl, 'obias/1', 'ofloor/1', 'autorouting', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/off_t'], ...
    'OutDataTypeStr', 'fixdt(1,11,0)');
add_line(mdl, 'ofloor/1', 'off_t/1', 'autorouting', 'on');

% ---- header constants A = 9, B = 7 ----
add_block('simulink/Sources/Constant', [mdl '/A_const'], 'Value', '9', ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts);
add_block('simulink/Sources/Constant', [mdl '/B_const'], 'Value', '7', ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts);

% ---- root outports ----
names = {'baseBits', 'offsetBits', 'center', 'offsets'};
dims  = {'1', '1', '1', '3'};
for k = 1:4
    add_block('simulink/Sinks/Out1', [mdl '/' names{k}], 'Port', num2str(k), ...
        'PortDimensions', dims{k}, 'SampleTime', Ts);
end
add_line(mdl, 'A_const/1', 'baseBits/1', 'autorouting', 'on');
add_line(mdl, 'B_const/1', 'offsetBits/1', 'autorouting', 'on');
add_line(mdl, 'center_t/1', 'center/1', 'autorouting', 'on');
add_line(mdl, 'off_t/1', 'offsets/1', 'autorouting', 'on');
end
