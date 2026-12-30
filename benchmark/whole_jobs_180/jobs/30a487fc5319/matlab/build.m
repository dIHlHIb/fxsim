function mdl = build()
% BUILD  Creates the kiln draft trim model in memory and returns its name.
%   Discrete step 0.5 s. Applied trim u satisfies
%     u[n] = sat( round_1/32( 0.75*u[n-1] + 0.5*(demand[n]-draft[n]) ) )
%   with round ties to the more positive value, sat to [-2.5, 2.5] V,
%   and u[-1] = -0.5 V.
%   The rounding and limiting are evaluated in exact integer arithmetic
%   (units of 1/32 V, and 1/128 V for the pre-rounding sum).

mdl = 'kiln_draft_trim';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);


set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'StopTime', '10');

fx = 'fixdt(1,16,5)';

% Root inports (order: demand, draft)
ind = [mdl '/demand'];
add_block('simulink/Sources/In1', ind, 'Position', [30 40 60 54]);
set_param(ind, 'Port', '1', 'OutDataTypeStr', fx, 'SampleTime', '0.5', ...
    'PortDimensions', '1');

inr = [mdl '/draft'];
add_block('simulink/Sources/In1', inr, 'Position', [30 110 60 124]);
set_param(inr, 'Port', '2', 'OutDataTypeStr', fx, 'SampleTime', '0.5', ...
    'PortDimensions', '1');

% Previous applied trim (state), initial -0.5 V
ud = [mdl '/Previous trim'];
add_block('simulink/Discrete/Unit Delay', ud, 'Position', [200 180 240 210]);
set_param(ud, 'SampleTime', '0.5', 'InitialCondition', '-0.5');

% Control law (MATLAB Function block)
law = [mdl '/Trim law'];
add_block('simulink/User-Defined Functions/MATLAB Function', law, ...
    'Position', [90 40 160 150]);

% Chart interface: three inputs and one output, all fixdt(1,16,5)
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', law);
names  = {'demand', 'draft', 'uprev'};
for k = 1:3
    d = Stateflow.Data(ch);
    d.Name = names{k};
    d.Scope = 'Input';
    d.DataType = fx;
    d.Port = k;
end
d = Stateflow.Data(ch);
d.Name = 'trim';
d.Scope = 'Output';
d.DataType = 'double';
d.Port = 1;

lines = { ...
 'function trim = trim_law(demand, draft, uprev)', ...
 '% Integer units: E, U in 1/32 V; N in 1/128 V.', ...
 'E = int32(double(demand) * 32) - int32(double(draft) * 32);', ...
 'U = int32(double(uprev) * 32);', ...
 'N = 3 * U + 2 * E;', ...
 '% nearest multiple of 4 units (1/32 V), ties toward +inf', ...
 'Q = idivide(N + 2, int32(4), ''floor'');', ...
 'Q = min(max(Q, int32(-80)), int32(80));', ...
 'trim = double(Q) / 32;'};
ch.Script = strjoin(lines, newline);

% Conversion of the exact grid value (multiple of 1/32 V) to the port data format
cv = [mdl '/To fixed'];
add_block('simulink/Signal Attributes/Data Type Conversion', cv, ...
    'Position', [200 40 240 70]);
set_param(cv, 'OutDataTypeStr', fx);

% Root outport
outb = [mdl '/trim'];
add_block('simulink/Sinks/Out1', outb, 'Position', [290 60 320 74]);
set_param(outb, 'Port', '1', 'OutDataTypeStr', fx);

% Wiring
add_line(mdl, 'demand/1', 'Trim law/1', 'autorouting', 'on');
add_line(mdl, 'draft/1', 'Trim law/2', 'autorouting', 'on');
add_line(mdl, 'Previous trim/1', 'Trim law/3', 'autorouting', 'on');
add_line(mdl, 'Trim law/1', 'To fixed/1', 'autorouting', 'on');
add_line(mdl, 'To fixed/1', 'Previous trim/1', 'autorouting', 'on');
add_line(mdl, 'To fixed/1', 'trim/1', 'autorouting', 'on');
end
