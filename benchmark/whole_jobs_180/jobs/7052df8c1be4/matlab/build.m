function mdl = build()
%BUILD Coating duty map model. Returns the name of the loaded model.
%   Ports: In1 finish fixdt(0,3,0); In2 speed fixdt(0,5,2) (word = speed*4);
%          Out1 widths fixdt(0,5,0) [3x1]; Out2 duty fixdt(0,13,12).
%   Calibration bank (12 knots, unsigned, W_f fractional bits):
%     finish 0, W=8: [41 75 139 200]   (nominal 164 299 557 801 /1024)
%     finish 1, W=7: [14 46 76 113]    (nominal 111 366 610 907 /1024)
%     finish 2, W=8: [17 85 183 241]   (nominal  69 340 732 965 /1024)
%   Widths [8 7 8] -> cost 4*23 = 92 bits; knot error sum 13/1024 <= 19/1024.

mdl = 'coat_duty_map';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125');

% Root inports
in1 = add_block('simulink/Sources/In1', [mdl '/finish'], 'Position', [30 40 60 54]);
set_param(in1, 'OutDataTypeStr', 'fixdt(0,3,0)', 'SampleTime', '0.125');
in2 = add_block('simulink/Sources/In1', [mdl '/speed'], 'Position', [30 110 60 124]);
set_param(in2, 'OutDataTypeStr', 'fixdt(0,5,2)', 'SampleTime', '0.125');

% Map function (combinational, no state, no latency)
fb = add_block('simulink/User-Defined Functions/MATLAB Function', [mdl '/duty_map'], ...
    'Position', [130 45 280 135]);
rt = sfroot;
chs = rt.find('-isa', 'Stateflow.EMChart');
ch = [];
for q = 1:numel(chs)
    if strcmp(chs(q).Path, [mdl '/duty_map'])
        ch = chs(q);
    end
end
ch.Script = coat_script();

% Explicit output conversions
cw = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/cast_widths'], ...
    'Position', [330 40 380 60]);
set_param(cw, 'OutDataTypeStr', 'fixdt(0,5,0)', 'RndMeth', 'Nearest');
cd = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/cast_duty'], ...
    'Position', [330 100 380 120]);
set_param(cd, 'OutDataTypeStr', 'fixdt(0,13,12)', 'RndMeth', 'Nearest');

% Root outports
ow = add_block('simulink/Sinks/Out1', [mdl '/widths'], 'Position', [450 40 480 54]);
set_param(ow, 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.125');
od = add_block('simulink/Sinks/Out1', [mdl '/duty'], 'Position', [450 100 480 114]);
set_param(od, 'OutDataTypeStr', 'fixdt(0,13,12)', 'SampleTime', '0.125');

add_line(mdl, 'finish/1', 'duty_map/1');
add_line(mdl, 'speed/1', 'duty_map/2');
add_line(mdl, 'duty_map/1', 'cast_duty/1');
add_line(mdl, 'duty_map/2', 'cast_widths/1');
add_line(mdl, 'cast_duty/1', 'duty/1');
add_line(mdl, 'cast_widths/1', 'widths/1');
end

function s = coat_script()
L = {
'function [duty, widths] = duty_map(finish, speed)'
'% Bank: knots in units of 2^-W_f, W = [8 7 8]; scale 2^(10-W) = [4 8 4].'
'Q = [41 75 139 200; 14 46 76 113; 17 85 183 241];'
'sc = [4 8 4];'
'fin = min(max(floor(double(finish)), 0), 2);'
'sw = min(max(floor(double(speed) * 4), 0), 12);'
'f = fin + 1;'
'k = floor(sw / 4);'
'j = sw - 4 * k;'
'c0 = k + 1;'
'c1 = min(c0 + 1, 4);'
'q0 = Q(f, c0);'
'q1 = Q(f, c1);'
'word = (4 * q0 + j * (q1 - q0)) * sc(f);'
'duty = word / 4096;'
'widths = [8; 7; 8];'
'end'};
s = strjoin(L, newline);
end
