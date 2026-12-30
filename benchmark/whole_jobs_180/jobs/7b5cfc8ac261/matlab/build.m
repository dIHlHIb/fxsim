function mdl = build()
% BUILD  Dye batch encoder: 2 dials -> 3 pump shares (fixdt(1,15,12)) + widths.
%   Returns the name of the loaded Simulink model.
%
%   Allocation (per tick, stateless):
%     ideal words: s1 = 2.5a, s2 = 1.25b, s3 = 4096 - s1 - s2  (a,b = dial words, 0..1024)
%     q1 multiple of 16  (u = 11, grid 2^(15-11))
%     q2 multiple of 8   (v = 12, grid 2^(15-12))
%     q3 = 4096 - q1 - q2, multiple of 8  (r = 12)
%     all within 8 words of ideal; the feasible pair with least total error is chosen.
%   Widths reported: [11; 12; 12]  (u+v+r = 35 <= 37).

mdl = 'dye_batch_encoder';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.0625', ...
    'SolverMode', 'SingleTasking');

% ---- root inport: dials
inD = [mdl '/dials'];
add_block('simulink/Sources/In1', inD, 'Position', [30 60 60 74]);
set_param(inD, 'OutDataTypeStr', 'fixdt(1,13,10)', 'PortDimensions', '2', ...
    'SampleTime', '0.0625');

% ---- allocation function
fcn = [mdl '/alloc_shares'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcn, ...
    'Position', [120 50 260 90]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcn);
ch.Script = alloc_script();

% ---- convert words/4096 to shares carrier
cvt = [mdl '/to_shares'];
add_block('simulink/Signal Attributes/Data Type Conversion', cvt, ...
    'Position', [300 55 340 85]);
set_param(cvt, 'OutDataTypeStr', 'fixdt(1,15,12)');

outS = [mdl '/shares'];
add_block('simulink/Sinks/Out1', outS, 'Position', [400 60 430 74]);
set_param(outS, 'SampleTime', '0.0625');

% ---- widths report
cst = [mdl '/widths_const'];
add_block('simulink/Sources/Constant', cst, 'Position', [120 150 180 180]);
set_param(cst, 'Value', '[11; 12; 12]', 'OutDataTypeStr', 'fixdt(1,8,2)', ...
    'SampleTime', '0.0625', 'VectorParams1D', 'on');

outW = [mdl '/widths'];
add_block('simulink/Sinks/Out1', outW, 'Position', [260 160 290 174]);
set_param(outW, 'SampleTime', '0.0625', 'PortDimensions', '3');

% ---- wiring
add_line(mdl, 'dials/1', 'alloc_shares/1');
add_line(mdl, 'alloc_shares/1', 'to_shares/1');
add_line(mdl, 'to_shares/1', 'shares/1');
add_line(mdl, 'widths_const/1', 'widths/1');

% The dials inport and sample times are the only timing sources.
set_param(outS, 'PortDimensions', '3');
end

function s = alloc_script()
% Script text for the MATLAB Function block (plain code, no runtime calls).
L = {
'function y = alloc_shares(d)'
'a = round(double(d(1)) * 1024);'
'b = round(double(d(2)) * 1024);'
'X1 = 10 * a;'
'X2 = 5 * b;'
'XS = X1 + X2;'
'b1 = floor(10 * a / 64);'
'b2 = floor(5 * b / 32);'
'best = -1;'
'q1b = 0;'
'q2b = 0;'
'for j1 = -3:3'
'    q1 = 16 * (b1 + j1);'
'    if q1 < 0 || q1 > 4096 || abs(4 * q1 - X1) > 32'
'        continue'
'    end'
'    for j2 = -3:3'
'        q2 = 8 * (b2 + j2);'
'        if q2 < 0 || q2 > 4096 || abs(4 * q2 - X2) > 32'
'            continue'
'        end'
'        s = q1 + q2;'
'        if s < 0 || s > 4096 || mod(s, 8) ~= 0 || abs(4 * s - XS) > 32'
'            continue'
'        end'
'        cost = abs(4 * q1 - X1) + abs(4 * q2 - X2);'
'        if best < 0 || cost < best'
'            best = cost;'
'            q1b = q1;'
'            q2b = q2;'
'        end'
'    end'
'end'
'q3 = 4096 - q1b - q2b;'
'y = [q1b; q2b; q3] / 4096;'
};
s = strjoin(L, newline);
end
