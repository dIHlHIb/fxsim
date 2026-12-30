function mdl = build()
%BUILD  Builds the contact-array texture filter model and returns its name.
%   Root Inport  'pickup'  : fixdt(1,12,5), 1-D (3), Ts = 1/256 s
%   Root Outport 'texture' : fixdt(1,11,5), 1-D (3), Ts = 1/256 s
%
%   For lane j at tick n:  d[j,n] = 3*x[j,n] - (x1+x2+x3)  (= 2x_j - sum of others)
%   texture[j,n] = sat_[-1024,1023]( floor((d[j,n] + 2 d[j,n-1] + d[j,n-2] + 4) / 8) )
%   floor(.+0.5) of the exact quotient == round-half-toward-+inf. Pre-tick-zero
%   history is zero, which is the persistent initial state below.

mdl = 'contact_texture_filter';
Ts  = '0.00390625';

if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
open_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', 'inf');

% ---- root Inport ----
inP = [mdl '/pickup'];
add_block('simulink/Sources/In1', inP, 'Position', [30 60 60 74]);
set_param(inP, 'PortDimensions', '3', 'OutDataTypeStr', 'fixdt(1,12,5)', ...
    'SampleTime', Ts);

% ---- MATLAB Function block: the filter ----
fcnP = [mdl '/texture_filter'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnP, ...
    'Position', [130 45 290 95]);

rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnP);
ch.Script = [ ...
'function y = texture_filter(u)' newline ...
'persistent dm1 dm2' newline ...
'if isempty(dm1)' newline ...
'    dm1 = zeros(3,1);' newline ...
'    dm2 = zeros(3,1);' newline ...
'end' newline ...
'x = round(double(u) * 32);          % stored words, exact' newline ...
'd = 3 * x - sum(x);                 % 2*x_j - (other two), exact' newline ...
'num = d + 2 * dm1 + dm2;            % ideal numerator, exact' newline ...
'w = floor((num + 4) / 8);           % round half toward +inf' newline ...
'w = min(max(w, -1024), 1023);       % saturate' newline ...
'dm2 = dm1;' newline ...
'dm1 = d;' newline ...
'y = w / 32;                         % exact value of word w (F = 5)' newline ...
'end' newline];

uD = ch.find('-isa', 'Stateflow.Data', 'Name', 'u');
uD.Scope = 'Input';
uD.DataType = 'fixdt(1,12,5)';
uD.Props.Array.Size = '[3 1]';
yD = ch.find('-isa', 'Stateflow.Data', 'Name', 'y');
yD.Scope = 'Output';
yD.DataType = 'double';
yD.Props.Array.Size = '[3 1]';

% ---- root Outport ----
outP = [mdl '/texture'];
add_block('simulink/Sinks/Out1', outP, 'Position', [360 60 390 74]);
set_param(outP, 'PortDimensions', '3', 'OutDataTypeStr', 'fixdt(1,11,5)', ...
    'SampleTime', Ts);

% ---- exact conversion of the word value to fixdt(1,11,5) ----
cvP = [mdl '/to_texture_type'];
add_block('simulink/Signal Attributes/Data Type Conversion', cvP, ...
    'Position', [310 55 340 85]);
set_param(cvP, 'OutDataTypeStr', 'fixdt(1,11,5)');

add_line(mdl, 'pickup/1', 'texture_filter/1', 'autorouting', 'on');
add_line(mdl, 'texture_filter/1', 'to_texture_type/1', 'autorouting', 'on');
add_line(mdl, 'to_texture_type/1', 'texture/1', 'autorouting', 'on');
end
