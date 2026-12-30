function name = build()
% Builds the jaw force/moment model in memory and returns its name.
% Chain: root Inports -> exact double linear map -> Data Type Conversion
% (round to nearest, saturate) -> root Outports.
%
% Derivation (all exact dyadic arithmetic, F = (3/4 c1, 5/8 c2, 7/8 c3) N,
% r = (1/2, 0, -1/4) m, M = couple):
%   jawForce  = R(F)          = (F_z, -F_x, -F_y)
%   jawMoment = R(M - r x F)  = (M_z - F_y/2, -M_x + F_y/4, -M_y - F_x/4 - F_z/2)
% Output types: jawForce fixdt(1,10,5) (LSB 1/32, error <= 1/64),
%               jawMoment fixdt(1,11,5) (LSB 1/32, error <= 1/64).
% Payload = 2*3*10 + 1*3*11 = 93 bits <= 93.

name = 'jaw_force_moment';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.015625', 'StopTime', '0.046875');

Ts = '0.015625';
TIn  = 'fixdt(1,13,8)';
TF   = 'fixdt(1,10,5)';
TM   = 'fixdt(1,11,5)';

% Root inports
inC = add_block('simulink/Sources/In1', [name '/cell']);
set_param(inC, 'OutDataTypeStr', TIn, 'PortDimensions', '3', 'SampleTime', Ts);
inM = add_block('simulink/Sources/In1', [name '/couple']);
set_param(inM, 'OutDataTypeStr', TIn, 'PortDimensions', '3', 'SampleTime', Ts);

% Exact conversion of stored words to double (values are dyadic, exact)
dC = add_block('simulink/Signal Attributes/Data Type Conversion', [name '/cell_to_double']);
set_param(dC, 'OutDataTypeStr', 'double');
dM = add_block('simulink/Signal Attributes/Data Type Conversion', [name '/couple_to_double']);
set_param(dM, 'OutDataTypeStr', 'double');

mx = add_block('simulink/Signal Routing/Mux', [name '/Mux']);
set_param(mx, 'Inputs', '2');

% u = [c1 c2 c3 m1 m2 m3]
K1 = [0 0 0.875 0 0 0; -0.75 0 0 0 0 0; 0 -0.625 0 0 0 0];         % jawForce
K2 = [0 -0.3125 0 0 0 1; 0 0.15625 0 -1 0 0; -0.1875 0 -0.4375 0 -1 0]; % jawMoment

g1 = add_block('simulink/Math Operations/Gain', [name '/ForceMap']);
set_param(g1, 'Gain', mat2str(K1), 'Multiplication', 'Matrix(K*u)');
g2 = add_block('simulink/Math Operations/Gain', [name '/MomentMap']);
set_param(g2, 'Gain', mat2str(K2), 'Multiplication', 'Matrix(K*u)');

qF = add_block('simulink/Signal Attributes/Data Type Conversion', [name '/ForceQuant']);
set_param(qF, 'OutDataTypeStr', TF, 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
qM = add_block('simulink/Signal Attributes/Data Type Conversion', [name '/MomentQuant']);
set_param(qM, 'OutDataTypeStr', TM, 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

outF = add_block('simulink/Sinks/Out1', [name '/jawForce']);
set_param(outF, 'OutDataTypeStr', TF, 'PortDimensions', '3', 'SampleTime', Ts);
outM = add_block('simulink/Sinks/Out1', [name '/jawMoment']);
set_param(outM, 'OutDataTypeStr', TM, 'PortDimensions', '3', 'SampleTime', Ts);

add_line(name, 'cell/1', 'cell_to_double/1');
add_line(name, 'couple/1', 'couple_to_double/1');
add_line(name, 'cell_to_double/1', 'Mux/1');
add_line(name, 'couple_to_double/1', 'Mux/2');
add_line(name, 'Mux/1', 'ForceMap/1');
add_line(name, 'Mux/1', 'MomentMap/1');
add_line(name, 'ForceMap/1', 'ForceQuant/1');
add_line(name, 'MomentMap/1', 'MomentQuant/1');
add_line(name, 'ForceQuant/1', 'jawForce/1');
add_line(name, 'MomentQuant/1', 'jawMoment/1');
end
