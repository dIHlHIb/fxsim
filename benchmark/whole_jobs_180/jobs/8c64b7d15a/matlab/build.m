function mdl = build()
%BUILD  Construct the two-picker arbiter model in memory and return its name.
%   Root inports : West, East   fixdt(1,13,4), 0.03125 s
%   Root outports: Grant        fixdt(0,3,0)   (0 none, 1 West, 2 East)
%                  Slack        fixdt(1,13,4)
%   Purely combinational: no state, no latency.

mdl = 'PickerArbiter';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.03125', 'StartTime', '0', 'StopTime', '1');

T13 = 'fixdt(1,13,4)';
T16 = 'fixdt(1,16,4)';
TG  = 'fixdt(0,3,0)';

% ---- root inports -------------------------------------------------------
inW = addb(mdl, 'simulink/Sources/In1', 'West', 'Port', '1', ...
    'OutDataTypeStr', T13, 'SampleTime', '0.03125');
inE = addb(mdl, 'simulink/Sources/In1', 'East', 'Port', '2', ...
    'OutDataTypeStr', T13, 'SampleTime', '0.03125');

% ---- constants (window bounds in ms, exact in F=4) ----------------------
cLo  = addb(mdl, 'simulink/Sources/Constant', 'WinLo', 'Value', '-0.75', 'OutDataTypeStr', T13);
cHi  = addb(mdl, 'simulink/Sources/Constant', 'WinHi', 'Value', '3.5', 'OutDataTypeStr', T13);
cPref= addb(mdl, 'simulink/Sources/Constant', 'EastLead', 'Value', '-0.375', 'OutDataTypeStr', T16);
cZ   = addb(mdl, 'simulink/Sources/Constant', 'Zero', 'Value', '0', 'OutDataTypeStr', T13);

% ---- qualification windows ---------------------------------------------
rWlo = addb(mdl, 'simulink/Logic and Bit Operations/Relational Operator', 'WgeLo', 'Operator', '>=');
rWhi = addb(mdl, 'simulink/Logic and Bit Operations/Relational Operator', 'WleHi', 'Operator', '<=');
qW   = addb(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'QualW', 'Operator', 'AND', 'Inputs', '2');
rElo = addb(mdl, 'simulink/Logic and Bit Operations/Relational Operator', 'EgeLo', 'Operator', '>=');
rEhi = addb(mdl, 'simulink/Logic and Bit Operations/Relational Operator', 'EleHi', 'Operator', '<=');
qE   = addb(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'QualE', 'Operator', 'AND', 'Inputs', '2');

% ---- East-minus-West difference and preference test ---------------------
dif  = addb(mdl, 'simulink/Math Operations/Sum', 'EminusW', 'Inputs', '+-', 'OutDataTypeStr', T16);
rD   = addb(mdl, 'simulink/Logic and Bit Operations/Relational Operator', 'EastLeads', 'Operator', '<=');

% ---- winner logic --------------------------------------------------------
nQW  = addb(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'NotQW', 'Operator', 'NOT');
nQE  = addb(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'NotQE', 'Operator', 'NOT');
nRD  = addb(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'NotEastLeads', 'Operator', 'NOT');
eOr  = addb(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'EastOr', 'Operator', 'OR', 'Inputs', '2');
wOr  = addb(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'WestOr', 'Operator', 'OR', 'Inputs', '2');
pE   = addb(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'PickEast', 'Operator', 'AND', 'Inputs', '2');
pW   = addb(mdl, 'simulink/Logic and Bit Operations/Logical Operator', 'PickWest', 'Operator', 'AND', 'Inputs', '2');

% ---- grant code ----------------------------------------------------------
gW   = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'GrantWest', 'OutDataTypeStr', TG, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
gE   = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'GrantEast', 'OutDataTypeStr', TG, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
gSum = addb(mdl, 'simulink/Math Operations/Sum', 'GrantSum', 'Inputs', '+++', 'OutDataTypeStr', TG);

% ---- slack selection ----------------------------------------------------
sW   = addb(mdl, 'simulink/Signal Routing/Switch', 'SlackWest', 'Criteria', 'u2 ~= 0');
sE   = addb(mdl, 'simulink/Signal Routing/Switch', 'SlackEast', 'Criteria', 'u2 ~= 0');

% ---- root outports ------------------------------------------------------
outG = addb(mdl, 'simulink/Sinks/Out1', 'Grant', 'Port', '1', 'OutDataTypeStr', TG);
outS = addb(mdl, 'simulink/Sinks/Out1', 'Slack', 'Port', '2', 'OutDataTypeStr', T13);

% ---- wiring ---------------------------------------------------------------
L = @(a, b) add_line(mdl, a, b, 'autorouting', 'on');
L([inW '/1'], [rWlo '/1']);  L([cLo '/1'], [rWlo '/2']);
L([inW '/1'], [rWhi '/1']);  L([cHi '/1'], [rWhi '/2']);
L([rWlo '/1'], [qW '/1']);   L([rWhi '/1'], [qW '/2']);
L([inE '/1'], [rElo '/1']);  L([cLo '/1'], [rElo '/2']);
L([inE '/1'], [rEhi '/1']);  L([cHi '/1'], [rEhi '/2']);
L([rElo '/1'], [qE '/1']);   L([rEhi '/1'], [qE '/2']);

L([inE '/1'], [dif '/1']);   L([inW '/1'], [dif '/2']);
L([dif '/1'], [rD '/1']);    L([cPref '/1'], [rD '/2']);

L([qW '/1'], [nQW '/1']);
L([qE '/1'], [nQE '/1']);
L([rD '/1'], [nRD '/1']);

% pickEast = qE AND (NOT qW OR eastLeads)
L([nQW '/1'], [eOr '/1']);   L([rD '/1'], [eOr '/2']);
L([qE '/1'], [pE '/1']);     L([eOr '/1'], [pE '/2']);
% pickWest = qW AND (NOT qE OR NOT eastLeads)
L([nQE '/1'], [wOr '/1']);   L([nRD '/1'], [wOr '/2']);
L([qW '/1'], [pW '/1']);     L([wOr '/1'], [pW '/2']);

L([pW '/1'], [gW '/1']);
L([pE '/1'], [gE '/1']);
L([gW '/1'], [gSum '/1']);
L([gE '/1'], [gSum '/2']);
L([gE '/1'], [gSum '/3']);
L([gSum '/1'], [outG '/1']);

% Slack = pickE ? East : (pickW ? West : 0)
L([inW '/1'], [sW '/1']);    L([pW '/1'], [sW '/2']);  L([cZ '/1'], [sW '/3']);
L([inE '/1'], [sE '/1']);    L([pE '/1'], [sE '/2']);  L([sW '/1'], [sE '/3']);
L([sE '/1'], [outS '/1']);

end

function p = addb(mdl, lib, name, varargin)
p = [mdl '/' name];
add_block(lib, p);
for k = 1:2:numel(varargin)
    set_param(p, varargin{k}, varargin{k+1});
end
p = name;   % wiring below uses names relative to the model
end

